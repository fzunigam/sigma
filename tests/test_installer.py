from __future__ import annotations

import os
import plistlib
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import pytest

from sigma import installer, updates
from sigma.updates import UpdateError


def fake_bundle(path: Path, version: str = "1.0.0", marker: str = "vieja") -> Path:
    """An app-shaped folder: enough for everything except a real signature."""
    contents = path / "Contents"
    (contents / "MacOS").mkdir(parents=True)
    (contents / "MacOS" / "Sigma").write_text(marker, encoding="utf-8")
    with (contents / "Info.plist").open("wb") as file:
        plistlib.dump({"CFBundleShortVersionString": version}, file)
    return path


def stub_command(folder: Path, name: str, script: str) -> None:
    """Put an executable earlier in PATH than the real one."""
    folder.mkdir(exist_ok=True)
    command = folder / name
    command.write_text(f"#!/bin/bash\n{script}\n", encoding="utf-8")
    command.chmod(0o755)


# --- Finding what to replace -----------------------------------------------


def test_running_from_source_cannot_update_itself():
    """A checkout has no bundle to swap, and git is the way to update it."""
    with pytest.raises(UpdateError, match="código fuente"):
        installer.install()


def test_the_bundle_is_found_from_the_running_executable(tmp_path, monkeypatch):
    bundle = fake_bundle(tmp_path / "Sigma.app")
    monkeypatch.setattr(installer.sys, "platform", "darwin")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(bundle / "Contents" / "MacOS" / "Sigma"))

    assert installer.installed_bundle() == bundle


def test_an_executable_outside_a_bundle_is_refused(tmp_path, monkeypatch):
    loose = tmp_path / "algun" / "lugar" / "Sigma"
    loose.parent.mkdir(parents=True)
    loose.write_text("", encoding="utf-8")
    monkeypatch.setattr(installer.sys, "platform", "darwin")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(loose))

    with pytest.raises(UpdateError, match="No se encontró la aplicación instalada"):
        installer.installed_bundle()


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX directory permissions")
def test_a_folder_that_needs_an_administrator_is_refused(tmp_path):
    """Sigma asks the user to drag it instead of asking for a password."""
    applications = tmp_path / "Applications"
    bundle = fake_bundle(applications / "Sigma.app")
    applications.chmod(0o555)
    try:
        with pytest.raises(UpdateError, match="no tiene permiso"):
            installer.require_writable(bundle)
    finally:
        applications.chmod(0o755)


# --- Refusing before downloading anything ----------------------------------


@pytest.fixture
def installed(tmp_path, monkeypatch) -> Path:
    """A writable fake install, so the guards can be reached one by one."""
    bundle = fake_bundle(tmp_path / "Applications" / "Sigma.app")
    monkeypatch.setattr(installer, "installed_bundle", lambda: bundle)
    monkeypatch.setattr(installer, "__version__", "1.1.1")
    return bundle


def test_without_connection_nothing_is_installed(installed, monkeypatch):
    monkeypatch.setattr(updates, "latest_release", lambda: None)

    with pytest.raises(UpdateError, match="conexión"):
        installer.install()


def test_the_latest_version_is_not_reinstalled(installed, monkeypatch):
    monkeypatch.setattr(
        updates, "latest_release", lambda: {"version": "1.1.1", "download_url": "https://x"}
    )

    with pytest.raises(UpdateError, match="ya está en la última versión"):
        installer.install()


def test_a_release_without_a_file_to_download_is_refused(installed, monkeypatch):
    monkeypatch.setattr(
        updates, "latest_release", lambda: {"version": "1.2.0", "download_url": None}
    )

    with pytest.raises(UpdateError, match="no trae un archivo para descargar"):
        installer.install()


# --- Checking the download -------------------------------------------------


def test_a_bundle_of_the_wrong_version_is_rejected(tmp_path, monkeypatch):
    """Defends against a release whose asset does not match its own tag."""
    bundle = fake_bundle(tmp_path / "Sigma.app", version="9.9.9")
    monkeypatch.setattr(installer.sys, "platform", "darwin")
    monkeypatch.setattr(
        installer.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0)
    )

    with pytest.raises(UpdateError, match="no es la versión 1.2.0"):
        installer._verify(bundle, "1.2.0")


def test_an_unpacked_folder_without_an_app_is_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(installer.sys, "platform", "darwin")
    monkeypatch.setattr(
        installer.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0)
    )
    empty = tmp_path / "nueva"
    empty.mkdir()

    with pytest.raises(UpdateError, match="llegó dañado"):
        installer._unpack(tmp_path / "algo.zip", empty)


def test_the_version_is_read_from_the_bundle(tmp_path):
    bundle = fake_bundle(tmp_path / "Sigma.app", version="1.2.0")

    assert installer.bundle_version(bundle) == "1.2.0"
    assert installer.bundle_version(tmp_path / "NoExiste.app") is None


# --- Staging ---------------------------------------------------------------


def test_a_verified_release_is_staged_and_the_swap_is_launched(
    installed, tmp_path, monkeypatch
):
    """The app is still untouched when install() returns: the script waits."""
    downloaded = fake_bundle(tmp_path / "descarga" / "Sigma.app", version="1.2.0", marker="nueva")
    launched: list[dict] = []

    monkeypatch.setattr(
        updates,
        "latest_release",
        lambda: {"version": "1.2.0", "download_url": "https://x/Sigma.zip"},
    )
    monkeypatch.setattr(installer, "_download", lambda url, destination: destination)
    monkeypatch.setattr(installer, "_unpack", lambda archive, destination: downloaded)
    monkeypatch.setattr(installer, "_verify", lambda bundle, version: None)
    monkeypatch.setattr(
        installer.subprocess, "Popen", lambda *args, **kwargs: launched.append(kwargs)
    )

    result = installer.install()

    assert result["version"] == "1.2.0"
    assert (installed / "Contents" / "MacOS" / "Sigma").read_text() == "vieja"
    environment = launched[0]["env"]
    assert environment["SIGMA_TARGET"] == str(installed)
    assert environment["SIGMA_NEW"] == str(downloaded)
    assert environment["SIGMA_PID"] == str(os.getpid())


# --- The swap itself -------------------------------------------------------


def run_swap(tmp_path, target: Path, new: Path, extra_path: Path | None = None):
    """Run the real script against a process that has already exited."""
    finished = subprocess.Popen(["/usr/bin/true"])
    finished.wait()

    script = tmp_path / "reemplazar.sh"
    script.write_text(installer.SWAP_SCRIPT, encoding="utf-8")
    script.chmod(0o755)

    stubs = tmp_path / "bin"
    stub_command(stubs, "open", f'echo "$1" >> "{tmp_path}/abierta.txt"')
    path = f"{stubs}:{extra_path}:/usr/bin:/bin" if extra_path else f"{stubs}:/usr/bin:/bin"

    return subprocess.run(
        ["/bin/bash", str(script)],
        env={
            "PATH": path,
            "SIGMA_PID": str(finished.pid),
            "SIGMA_NEW": str(new),
            "SIGMA_TARGET": str(target),
            "SIGMA_PREVIOUS": str(tmp_path / "anterior.app"),
        },
        capture_output=True,
        text=True,
    )


@pytest.mark.skipif(sys.platform == "win32", reason="macOS bash swap script")
def test_the_swap_replaces_the_app_and_opens_it(tmp_path):
    target = fake_bundle(tmp_path / "Applications" / "Sigma.app", marker="vieja")
    new = fake_bundle(tmp_path / "descarga" / "Sigma.app", version="1.2.0", marker="nueva")

    result = run_swap(tmp_path, target, new)

    assert result.returncode == 0
    assert (target / "Contents" / "MacOS" / "Sigma").read_text() == "nueva"
    assert installer.bundle_version(target) == "1.2.0"
    assert (tmp_path / "abierta.txt").read_text().strip() == str(target)


@pytest.mark.skipif(sys.platform == "win32", reason="macOS bash swap script")
def test_a_failed_copy_puts_the_working_app_back(tmp_path):
    """Nobody is left without an application because a copy broke halfway."""
    target = fake_bundle(tmp_path / "Applications" / "Sigma.app", marker="vieja")
    new = fake_bundle(tmp_path / "descarga" / "Sigma.app", version="1.2.0", marker="nueva")
    broken = tmp_path / "roto"
    stub_command(broken, "ditto", "exit 1")

    result = run_swap(tmp_path, target, new, extra_path=broken)

    assert result.returncode == 1
    assert (target / "Contents" / "MacOS" / "Sigma").read_text() == "vieja"
    assert (tmp_path / "abierta.txt").read_text().strip() == str(target)


@pytest.mark.skipif(sys.platform == "win32", reason="macOS bash swap script")
def test_the_swap_never_touches_an_app_that_is_still_running(tmp_path, monkeypatch):
    """The loop gives up instead of replacing a bundle in use."""
    target = fake_bundle(tmp_path / "Applications" / "Sigma.app", marker="vieja")
    new = fake_bundle(tmp_path / "descarga" / "Sigma.app", marker="nueva")

    # One turn of the wait loop instead of twenty seconds of it.
    script = tmp_path / "reemplazar.sh"
    script.write_text(installer.SWAP_SCRIPT.replace("seq 1 200", "seq 1 1"), encoding="utf-8")
    alive = subprocess.Popen(["/bin/sleep", "5"])
    try:
        result = subprocess.run(
            ["/bin/bash", str(script)],
            env={
                "PATH": "/usr/bin:/bin",
                "SIGMA_PID": str(alive.pid),
                "SIGMA_NEW": str(new),
                "SIGMA_TARGET": str(target),
                "SIGMA_PREVIOUS": str(tmp_path / "anterior.app"),
            },
            capture_output=True,
        )
    finally:
        alive.terminate()
        alive.wait()

    assert result.returncode == 1
    assert (target / "Contents" / "MacOS" / "Sigma").read_text() == "vieja"


# --- Windows installer -----------------------------------------------------


def fake_windows_install(path: Path, version: str = "2.1.0") -> Path:
    internal = path / "_internal"
    internal.mkdir(parents=True, exist_ok=True)
    (path / "Sigma.exe").write_text("exe", encoding="utf-8")
    (internal / "VERSION").write_text(f"{version}\n", encoding="utf-8")
    return path


def test_windows_installed_bundle_is_the_folder_containing_sigma_exe(tmp_path, monkeypatch):
    folder = fake_windows_install(tmp_path / "Sigma")
    monkeypatch.setattr(installer.sys, "platform", "win32")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(folder / "Sigma.exe"))

    assert installer.installed_bundle() == folder.resolve()


def test_windows_version_is_read_from_internal_version_file(tmp_path):
    folder = fake_windows_install(tmp_path / "Sigma", version="2.1.0")
    assert installer.bundle_version(folder) == "2.1.0"


def test_windows_unpack_extracts_zip_and_verifies_version(tmp_path, monkeypatch):
    monkeypatch.setattr(installer.sys, "platform", "win32")
    archive = tmp_path / "Sigma-Windows-x64.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("Sigma/Sigma.exe", "binary")
        zf.writestr("Sigma/_internal/VERSION", "2.1.0\n")

    unpacked = installer._unpack(archive, tmp_path / "nueva")
    assert (unpacked / "Sigma.exe").is_file()
    installer._verify(unpacked, "2.1.0")

    with pytest.raises(UpdateError, match="no es la versión 2.2.0"):
        installer._verify(unpacked, "2.2.0")


def test_windows_unpack_rejects_zip_slip(tmp_path, monkeypatch):
    monkeypatch.setattr(installer.sys, "platform", "win32")
    archive = tmp_path / "bad.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("../escape.txt", "nope")

    with pytest.raises(UpdateError, match="llegó dañado"):
        installer._unpack(archive, tmp_path / "nueva")


def test_windows_launch_swap_writes_powershell_script(tmp_path, monkeypatch):
    monkeypatch.setattr(installer.sys, "platform", "win32")
    target = fake_windows_install(tmp_path / "Sigma", version="2.0.0")
    new = fake_windows_install(tmp_path / "nueva" / "Sigma", version="2.1.0")
    staging = tmp_path / "staging"
    staging.mkdir()
    launched: list[tuple[tuple, dict]] = []

    monkeypatch.setattr(
        installer.subprocess, "Popen", lambda *args, **kwargs: launched.append((args, kwargs))
    )

    installer._launch_swap(new, target, staging)

    assert (staging / "reemplazar.ps1").is_file()
    cmd = launched[0][0][0]
    env = launched[0][1]["env"]
    assert cmd[0] == "powershell.exe"
    assert env["SIGMA_TARGET"] == str(target)
    assert env["SIGMA_NEW"] == str(new)
    assert env["SIGMA_PID"] == str(os.getpid())


def launch_swap_from_inside(target: Path, new: Path, staging: Path) -> None:
    """Hand over the swap the way the real app does.

    From a process that is about to exit and whose working folder is the app
    itself, which is how the Start menu shortcut opens Sigma.
    """
    staging.mkdir()
    code = (
        "import sys; from pathlib import Path; from sigma import installer; "
        "installer._launch_swap(*map(Path, sys.argv[1:]))"
    )
    source = str(Path(installer.__file__).resolve().parents[1])
    subprocess.run(
        [sys.executable, "-c", code, str(new), str(target), str(staging)],
        cwd=target,
        env={**os.environ, "PYTHONPATH": source},
        check=True,
    )


def runnable_windows_install(path: Path, version: str) -> Path:
    """A fake install whose Sigma.exe can really be started (and exits at once)."""
    folder = fake_windows_install(path, version=version)
    system = Path(os.environ["SYSTEMROOT"]) / "System32"
    shutil.copyfile(system / "whoami.exe", folder / "Sigma.exe")
    return folder


def wait_until(condition, seconds: float = 40) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.2)
    return False


@pytest.mark.skipif(sys.platform != "win32", reason="Windows PowerShell swap script")
def test_windows_swap_replaces_the_folder_the_app_was_opened_from(tmp_path):
    target = runnable_windows_install(tmp_path / "Programs" / "Sigma", version="2.0.0")
    (target / "unins000.exe").write_text("uninstaller", encoding="utf-8")
    new = runnable_windows_install(tmp_path / "nueva" / "Sigma", version="2.1.0")
    staging = tmp_path / "staging"

    launch_swap_from_inside(target, new, staging)

    previous = target.with_name("Sigma.anterior")
    done = wait_until(
        lambda: installer.bundle_version(target) == "2.1.0" and not previous.exists()
    )
    assert done, (staging / "reemplazar.log").read_text(errors="replace")
    assert (target / "unins000.exe").read_text(encoding="utf-8") == "uninstaller"


@pytest.mark.skipif(sys.platform != "win32", reason="Windows PowerShell swap script")
def test_windows_failed_copy_puts_the_working_app_back(tmp_path):
    target = runnable_windows_install(tmp_path / "Programs" / "Sigma", version="2.0.0")
    staging = tmp_path / "staging"

    launch_swap_from_inside(target, tmp_path / "no-existe", staging)

    # The log gets the copy error right before the old folder is put back.
    log = staging / "reemplazar.log"
    assert wait_until(lambda: log.stat().st_size > 0)
    assert wait_until(lambda: installer.bundle_version(target) == "2.0.0")
    assert not target.with_name("Sigma.anterior").exists()
