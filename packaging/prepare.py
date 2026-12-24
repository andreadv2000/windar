"""Files the PyInstaller and Inno Setup builds need: the .ico, the exe version info and the installer defines.

Run by scripts/build.ps1 from the project environment: `uv run python packaging/prepare.py`.
"""

import shutil
import sys
from pathlib import Path

from windows_toasts.register_hkey_aumid import activator_clsid

from wincal import __version__
from wincal.desktop.icon import icon_path
from wincal.desktop.toasts import APP_ID

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build" / "packaging"

VERSION_INFO = """\
VSVersionInfo(
  ffi=FixedFileInfo(filevers={tuple}, prodvers={tuple}, mask=0x3f, flags=0x0, OS=0x40004,
                    fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', 'Andrea Di Vincenzo'),
      StringStruct('FileDescription', 'Windar'),
      StringStruct('FileVersion', '{version}'),
      StringStruct('InternalName', 'Windar'),
      StringStruct('OriginalFilename', 'Windar.exe'),
      StringStruct('ProductName', 'Windar'),
      StringStruct('ProductVersion', '{version}')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(icon_path(light=False), OUT / "windar.ico")  # an .exe has one icon: the dark one
    parts = [int(p) for p in __version__.split(".")][:4]
    numbers = tuple(parts + [0] * (4 - len(parts)))
    (OUT / "version_info.txt").write_text(
        VERSION_INFO.format(tuple=numbers, version=__version__), encoding="utf-8"
    )
    # Read by installer.iss through #include: the uninstaller removes what Windar registered.
    (OUT / "defines.iss").write_text(
        f'#define AppVersion "{__version__}"\n'
        f'#define AppId "{APP_ID}"\n'
        f'#define ActivatorGuid "{activator_clsid(APP_ID)}"\n',
        encoding="utf-8",
    )
    print(f"Prepared {OUT} for Windar {__version__}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
