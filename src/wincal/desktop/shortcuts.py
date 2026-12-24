"""The icon of Windar's shortcuts: Start menu, desktop, taskbar. They show it while Windar is closed too."""

import logging
import os
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import pythoncom
import win32timezone  # noqa: F401  # pywin32 loads it for a shortcut's dates: PyInstaller must see it
from win32com.shell import shell, shellcon

log = logging.getLogger(__name__)

_PINNED = r"Microsoft\Internet Explorer\Quick Launch\User Pinned\TaskBar"


def folders() -> list[Path]:
    """Where this user's shortcuts are. Windows knows the desktop's place, which OneDrive can move."""
    found = [
        Path(shell.SHGetFolderPath(0, folder, 0, 0))
        for folder in (shellcon.CSIDL_PROGRAMS, shellcon.CSIDL_DESKTOPDIRECTORY)
    ]
    if roaming := os.environ.get("APPDATA"):
        found.append(Path(roaming) / _PINNED)
    return found


def set_icon(program: str, icon: Path, places: Iterable[Path] | None = None) -> int:
    """Give `icon` to every shortcut that starts `program`; how many changed. Failures are only logged."""
    changed = 0
    pythoncom.CoInitialize()
    try:
        for folder in folders() if places is None else places:
            for path in folder.glob("*.lnk"):
                try:
                    changed += _set_one(path, program, icon)
                except (pythoncom.com_error, OSError):
                    log.debug("Could not update the shortcut %s", path, exc_info=True)
    except Exception:
        log.exception("Could not update the shortcuts' icon")
    finally:
        pythoncom.CoUninitialize()
    return changed


def _set_one(path: Path, program: str, icon: Path) -> bool:
    link: Any = pythoncom.CoCreateInstance(
        shell.CLSID_ShellLink, None, pythoncom.CLSCTX_INPROC_SERVER, shell.IID_IShellLink
    )
    file = link.QueryInterface(pythoncom.IID_IPersistFile)
    file.Load(str(path))
    if os.path.normcase(link.GetPath(shell.SLGP_RAWPATH)[0]) != os.path.normcase(program):
        return False
    if os.path.normcase(link.GetIconLocation()[0]) == os.path.normcase(icon):
        return False
    link.SetIconLocation(str(icon), 0)
    file.Save(str(path), True)
    shell.SHChangeNotify(shellcon.SHCNE_UPDATEITEM, shellcon.SHCNF_PATHW, str(path), None)
    return True
