# PyInstaller spec for Windar: one folder (dist/Windar) with Windar.exe, no console.
# Build with scripts/build.ps1, which first builds the UI and the icon this file expects.
# ruff: noqa
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).parent
BUILD = ROOT / "build" / "packaging"

# Windar's own keys, for signing in with one click (docs/development.md). Optional.
app_keys = ROOT / "src" / "wincal" / "app_keys.json"

hidden = [
    "pystray._win32",
    *collect_submodules("windows_toasts"),
    *collect_submodules("winrt"),
    *collect_submodules("keyring.backends"),
]

a = Analysis(
    [str(ROOT / "packaging" / "windar_main.py")],
    pathex=[str(ROOT / "src")],
    datas=[
        (str(ROOT / "frontend" / "dist" / "index.html"), "ui"),
        (str(ROOT / "src" / "wincal" / "icons"), "wincal/icons"),
        *([(str(app_keys), "wincal")] if app_keys.is_file() else []),
    ],
    hiddenimports=hidden,
    hookspath=[str(ROOT / "packaging" / "hooks")],
    excludes=["tkinter", "pytest", "mypy", "ruff", "IPython"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Windar",
    icon=str(BUILD / "windar.ico"),
    version=str(BUILD / "version_info.txt"),
    console=False,
    disable_windowed_traceback=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="Windar", upx=False)
