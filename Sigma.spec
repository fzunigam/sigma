# PyInstaller spec for Sigma (macOS and Windows).
#
# Build on macOS:   make app
# Build on Windows: powershell -ExecutionPolicy Bypass -File scripts/build_windows_app.ps1
#
# Both platforms share this single spec so version, static assets, hidden
# imports and excludes are maintained in one place.
#
# The excludes below matter. PyInstaller walks whatever is importable in the
# active environment, and without them a development machine drags numpy,
# IPython, Jupyter and matplotlib into the bundle — hundreds of megabytes the
# app never touches. `unittest` must stay in: fpdf2 (the claim PDF) imports it,
# and the packaged app does not even start without it.

import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

sys.setrecursionlimit(5000)

IS_MACOS = sys.platform == "darwin"
IS_WINDOWS = sys.platform == "win32"

PROJECT = Path(SPECPATH)
STATIC = PROJECT / "src" / "sigma" / "web" / "static"
ICON = PROJECT / "build" / ("logo.icns" if IS_MACOS else "logo.ico")

sys.path.insert(0, str(PROJECT / "src"))
from sigma import __version__ as VERSION  # noqa: E402

EXCLUDES = [
    "numpy",
    "pandas",
    "matplotlib",
    "scipy",
    "IPython",
    "jupyter",
    "jupyter_client",
    "jupyter_core",
    "notebook",
    "ipykernel",
    "jedi",
    "zmq",
    "tornado",
    "pytest",
    "_pytest",
    "setuptools",
    "pip",
    "tkinter",
    "test",
]

datas = [(str(STATIC), "sigma/web/static")]
binaries = []
hiddenimports = ["uvicorn.logging", "uvicorn.protocols", "uvicorn.lifespan"]

if IS_WINDOWS:
    # Written alongside the build so sigma/installer.py can verify a downloaded
    # Windows release matches its tag before replacing the installed folder.
    version_file = PROJECT / "build" / "VERSION"
    version_file.parent.mkdir(parents=True, exist_ok=True)
    version_file.write_text(f"{VERSION}\n", encoding="utf-8")
    datas.append((str(version_file), "."))
    # pywebview loads WebView2 .NET assemblies and WebView2Loader.dll from webview/lib.
    datas += collect_data_files("webview")
    binaries += collect_dynamic_libs("webview")
    hiddenimports += [
        "webview.platforms.winforms",
        "webview.platforms.edgechromium",
        "clr",
        "pythonnet",
    ]

analysis = Analysis(
    [str(PROJECT / "src" / "sigma" / "main.py")],
    pathex=[str(PROJECT / "src")],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=EXCLUDES,
    noarchive=False,
)

pyz = PYZ(analysis.pure)

exe = EXE(
    pyz,
    analysis.scripts,
    [],
    exclude_binaries=True,
    name="Sigma",
    icon=str(ICON) if (IS_WINDOWS and ICON.exists()) else None,
    console=False,
    strip=False,
    upx=False,
)

collection = COLLECT(
    exe,
    analysis.binaries,
    analysis.datas,
    strip=False,
    upx=False,
    name="Sigma",
)

if IS_MACOS:
    app = BUNDLE(
        collection,
        name="Sigma.app",
        icon=str(ICON) if ICON.exists() else None,
        bundle_identifier="com.fzunigam.sigma",
        info_plist={
            "CFBundleName": "Sigma",
            "CFBundleDisplayName": "Sigma",
            "CFBundleShortVersionString": VERSION,
            "CFBundleVersion": VERSION,
            "NSHighResolutionCapable": True,
            "LSApplicationCategoryType": "public.app-category.finance",
            "NSHumanReadableCopyright": "MIT",
        },
    )
