"""Install a published release over the copy of Sigma that is running.

The people who use Sigma should not have to know what a zip is. This module
does what they would otherwise do by hand: download the release, check it is
intact, put it in place of the installed app and open it again.

Three rules shape it:

* **Nothing is replaced while the app is running.** The swap happens in a
  detached shell script that first waits for this process to exit. Python
  stages everything, launches the script and quits; the script does the move.
* **The old bundle is never thrown away until the new one is in place.** It is
  moved aside, and put back if the copy fails.
* **A broken download must not reach ``/Applications``.** The bundle is checked
  before anything is touched: its signature has to validate and its version has
  to be the one that was promised.

The database is not involved at any point: it lives in a file the user chose,
outside the app.
"""

from __future__ import annotations

import os
import plistlib
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

from sigma import __version__, updates
from sigma.updates import UpdateError

DOWNLOAD_TIMEOUT_SECONDS = 120

# Waits up to twenty seconds for the window to go away, then gives up rather
# than replacing a bundle that is still in use.
SWAP_SCRIPT = """#!/bin/bash
# Written by sigma/installer.py. Lives in a temporary folder, together with
# the downloaded bundle and the one being replaced.
set -u

for _ in $(seq 1 200); do
  kill -0 "$SIGMA_PID" 2>/dev/null || break
  sleep 0.1
done
if kill -0 "$SIGMA_PID" 2>/dev/null; then
  exit 1
fi

rm -rf "$SIGMA_PREVIOUS"
mv "$SIGMA_TARGET" "$SIGMA_PREVIOUS" || exit 1

if ! ditto "$SIGMA_NEW" "$SIGMA_TARGET"; then
  # Put back what was working before and reopen it: never leave the machine
  # without an app because a copy failed halfway.
  rm -rf "$SIGMA_TARGET"
  mv "$SIGMA_PREVIOUS" "$SIGMA_TARGET"
  open "$SIGMA_TARGET"
  exit 1
fi

open "$SIGMA_TARGET"
"""

# Windows equivalent: waits for the running process to exit, renames the old
# folder (retrying while antivirus or WebView2 still hold it), copies the new
# folder in (works across drives), rolls back on failure, and reopens Sigma.exe.
WINDOWS_SWAP_SCRIPT = r"""# Written by sigma/installer.py. Lives in a temp folder with
# the downloaded build and the one being replaced.
$ErrorActionPreference = 'Stop'

$targetPid = [int]$env:SIGMA_PID
$newDir = $env:SIGMA_NEW
$targetDir = $env:SIGMA_TARGET
$prevDir = $env:SIGMA_PREVIOUS

$exited = $false
for ($i = 0; $i -lt 200; $i++) {
    if (-not (Get-Process -Id $targetPid -ErrorAction SilentlyContinue)) {
        $exited = $true
        break
    }
    Start-Sleep -Milliseconds 100
}
if (-not $exited) {
    exit 1
}

Start-Sleep -Milliseconds 300

if (Test-Path -LiteralPath $prevDir) {
    Remove-Item -LiteralPath $prevDir -Recurse -Force
}

$moved = $false
for ($i = 0; $i -lt 60; $i++) {
    try {
        Move-Item -LiteralPath $targetDir -Destination $prevDir -Force
        $moved = $true
        break
    } catch {
        Start-Sleep -Milliseconds 250
    }
}
if (-not $moved) {
    # Still the old version, but never leave the user without a window.
    Start-Process -FilePath (Join-Path $targetDir 'Sigma.exe') -WorkingDirectory $targetDir
    exit 1
}

try {
    Copy-Item -LiteralPath $newDir -Destination $targetDir -Recurse -Force
    # The installer's uninstaller is not part of the zip; without it Sigma could
    # no longer be removed from Windows settings.
    Get-ChildItem -LiteralPath $prevDir -Filter 'unins*' -File |
        Copy-Item -Destination $targetDir -Force
} catch {
    Write-Output $_
    if (Test-Path -LiteralPath $targetDir) {
        Remove-Item -LiteralPath $targetDir -Recurse -Force -ErrorAction SilentlyContinue
    }
    Move-Item -LiteralPath $prevDir -Destination $targetDir -Force
    Start-Process -FilePath (Join-Path $targetDir 'Sigma.exe') -WorkingDirectory $targetDir
    exit 1
}

Start-Process -FilePath (Join-Path $targetDir 'Sigma.exe') -WorkingDirectory $targetDir
Remove-Item -LiteralPath $prevDir -Recurse -Force -ErrorAction SilentlyContinue
"""


def _manual_hint() -> str:
    if sys.platform == "win32":
        return "Descárgala desde GitHub y reemplaza la carpeta de Sigma manualmente."
    return "Descárgala desde GitHub y arrástrala a tu carpeta Aplicaciones."


def install() -> dict[str, Any]:
    """Download the newest release and hand the swap to a detached script.

    Returns as soon as the new bundle is verified and staged. Closing the
    window is the caller's job — the script is already waiting for it.
    """
    target = installed_bundle()

    release = updates.latest_release()
    if release is None:
        raise UpdateError(
            "No se pudo comprobar si hay una versión nueva. Revisa tu conexión a internet."
        )

    version = release["version"]
    if not updates.is_newer(version, __version__):
        raise UpdateError("Sigma ya está en la última versión.")
    if not release["download_url"]:
        raise UpdateError(
            f"La versión {version} no trae un archivo para descargar. {_manual_hint()}"
        )

    require_writable(target)

    staging = Path(tempfile.mkdtemp(prefix="sigma-update-"))
    try:
        archive = _download(release["download_url"], staging / updates.asset_name())
        bundle = _unpack(archive, staging / "nueva")
        _verify(bundle, version)
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise

    _launch_swap(bundle, target, staging)
    return {"version": version, "installed_at": str(target)}


def installed_bundle() -> Path:
    """The ``.app`` (macOS) or application folder (Windows) this process runs from."""
    if not getattr(sys, "frozen", False):
        raise UpdateError(
            "Esta copia de Sigma se está ejecutando desde el código fuente, "
            "así que no puede actualizarse sola."
        )

    executable = Path(sys.executable).resolve()
    if sys.platform == "win32":
        folder = executable.parent
        if not (folder / "Sigma.exe").is_file():
            raise UpdateError(f"No se encontró la aplicación instalada. {_manual_hint()}")
        return folder

    # …/Sigma.app/Contents/MacOS/Sigma → …/Sigma.app
    bundle = executable.parents[2]
    if bundle.suffix != ".app":
        raise UpdateError(f"No se encontró la aplicación instalada. {_manual_hint()}")
    return bundle


def require_writable(bundle: Path) -> None:
    """Refuse early if the swap would need administrator privileges.

    An app installed in a user-writable folder can be replaced in place; one
    installed in a protected system folder (root-owned ``/Applications`` or
    ``Program Files``) needs elevation, so Sigma asks the user to replace it
    manually instead.
    """
    if sys.platform == "win32":
        if not _dir_writable(bundle.parent) or not _dir_writable(bundle):
            raise UpdateError(
                f"Sigma no tiene permiso para reemplazarse en {bundle.parent}. {_manual_hint()}"
            )
        return

    if not os.access(bundle, os.W_OK) or not os.access(bundle.parent, os.W_OK):
        raise UpdateError(
            f"Sigma no tiene permiso para reemplazarse en {bundle.parent}. "
            "Descarga la versión nueva desde GitHub y arrástrala tú a esa carpeta."
        )


def _dir_writable(folder: Path) -> bool:
    """Test real write permission on a directory (reliable on NTFS)."""
    probe = folder / f".sigma-write-check-{os.getpid()}"
    try:
        probe.write_text("", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return True
    except OSError:
        return False


def _download(url: str, destination: Path) -> Path:
    request = urllib.request.Request(url, headers={"User-Agent": "Sigma"})
    try:
        with urllib.request.urlopen(
            request, timeout=DOWNLOAD_TIMEOUT_SECONDS, context=updates.ssl_context()
        ) as response, destination.open("wb") as file:
            shutil.copyfileobj(response, file)
    except Exception as exc:
        raise UpdateError(
            "No se pudo descargar la versión nueva. Revisa tu conexión e inténtalo de nuevo."
        ) from exc
    return destination


def _unpack(archive: Path, destination: Path) -> Path:
    """Expand the downloaded release archive into ``destination``."""
    if sys.platform == "win32":
        return _unpack_windows(archive, destination)

    # macOS uses ``ditto``: plain unzip flattens the symlinks in a bundle.
    result = subprocess.run(
        ["ditto", "-x", "-k", str(archive), str(destination)],
        capture_output=True,
        check=False,
    )
    bundles = sorted(destination.glob("*.app")) if destination.exists() else []
    if result.returncode != 0 or not bundles:
        raise UpdateError(
            "El archivo descargado llegó dañado. Inténtalo de nuevo en un momento."
        )
    return bundles[0]


def _unpack_windows(archive: Path, destination: Path) -> Path:
    """Extract a Windows release zip safely and locate the folder containing ``Sigma.exe``."""
    destination.mkdir(parents=True, exist_ok=True)
    root = destination.resolve()
    try:
        with zipfile.ZipFile(archive) as zf:
            for member in zf.infolist():
                target = (root / member.filename).resolve()
                if not target.is_relative_to(root):
                    raise UpdateError(
                        "El archivo descargado llegó dañado. Inténtalo de nuevo en un momento."
                    )
            zf.extractall(root)
    except UpdateError:
        raise
    except Exception as exc:
        raise UpdateError(
            "El archivo descargado llegó dañado. Inténtalo de nuevo en un momento."
        ) from exc

    exes = sorted(root.rglob("Sigma.exe"))
    if not exes:
        raise UpdateError(
            "El archivo descargado llegó dañado. Inténtalo de nuevo en un momento."
        )
    return exes[0].parent


def _verify(bundle: Path, expected_version: str) -> None:
    """Check the downloaded build before it is allowed to replace the installed one."""
    if sys.platform != "win32":
        signature = subprocess.run(
            ["codesign", "--verify", "--deep", "--strict", str(bundle)],
            capture_output=True,
            check=False,
        )
        if signature.returncode != 0:
            raise UpdateError(
                "El archivo descargado llegó dañado: macOS no lo abriría. "
                "Inténtalo de nuevo en un momento."
            )
    elif not (bundle / "Sigma.exe").is_file():
        raise UpdateError(
            "El archivo descargado llegó dañado. Inténtalo de nuevo en un momento."
        )

    found = bundle_version(bundle)
    if found != expected_version:
        raise UpdateError(
            f"El archivo descargado no es la versión {expected_version}. {_manual_hint()}"
        )


def bundle_version(bundle: Path) -> str | None:
    """Version of an app bundle (macOS ``Info.plist``) or Windows folder (``VERSION``)."""
    plist = bundle / "Contents" / "Info.plist"
    if plist.is_file():
        try:
            with plist.open("rb") as file:
                return plistlib.load(file).get("CFBundleShortVersionString")
        except Exception:
            return None

    for candidate in (bundle / "VERSION", bundle / "_internal" / "VERSION"):
        if candidate.is_file():
            try:
                text = candidate.read_text(encoding="utf-8").strip()
                return text or None
            except OSError:
                return None
    return None


def _launch_swap(new_bundle: Path, target: Path, staging: Path) -> None:
    """Start the detached script that waits for this process to exit.

    The paths travel in the environment rather than inside the script text, so
    there is nothing to quote and nothing to get wrong.
    """
    if sys.platform == "win32":
        _launch_swap_windows(new_bundle, target, staging)
        return

    script = staging / "reemplazar.sh"
    script.write_text(SWAP_SCRIPT, encoding="utf-8")
    script.chmod(0o755)

    environment = {
        "PATH": "/usr/bin:/bin",
        "SIGMA_PID": str(os.getpid()),
        "SIGMA_NEW": str(new_bundle),
        "SIGMA_TARGET": str(target),
        # Kept, not deleted: if the new version turns out not to open, the
        # previous one is still sitting there until macOS clears the folder.
        "SIGMA_PREVIOUS": str(staging / "anterior.app"),
    }

    log = (staging / "reemplazar.log").open("w")
    subprocess.Popen(  # noqa: S603 — fixed script, paths passed as environment
        ["/bin/bash", str(script)],
        env=environment,
        stdout=log,
        stderr=subprocess.STDOUT,
        # Its own session, so closing the window does not take it down with us.
        start_new_session=True,
    )


def _launch_swap_windows(new_bundle: Path, target: Path, staging: Path) -> None:
    script = staging / "reemplazar.ps1"
    script.write_text(WINDOWS_SWAP_SCRIPT, encoding="utf-8")

    environment = dict(os.environ)
    environment.update(
        {
            "SIGMA_PID": str(os.getpid()),
            "SIGMA_NEW": str(new_bundle),
            "SIGMA_TARGET": str(target),
            # Next to the app, not in the temp folder: Windows cannot move a
            # folder to another drive, and the app may not live on C:.
            "SIGMA_PREVIOUS": str(target.with_name(f"{target.name}.anterior")),
            # The reopened app must not take itself for a child of this one.
            "PYINSTALLER_RESET_ENVIRONMENT": "1",
        }
    )

    # Never DETACHED_PROCESS: without a console, powershell.exe exits with code 0
    # and does not run the script. A child outlives its parent on Windows anyway.
    flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | getattr(
        subprocess, "CREATE_NO_WINDOW", 0
    )
    log = (staging / "reemplazar.log").open("w", encoding="utf-8")
    subprocess.Popen(  # noqa: S603 — fixed script, paths passed as environment
        [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-WindowStyle",
            "Hidden",
            "-File",
            str(script),
        ],
        env=environment,
        # The shortcut starts Sigma inside its own folder. Inheriting that would
        # make the script itself the one keeping the folder from being moved.
        cwd=staging,
        stdout=log,
        stderr=subprocess.STDOUT,
        creationflags=flags,
    )
