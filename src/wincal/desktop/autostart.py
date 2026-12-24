"""Start with Windows through the per-user Run key (no admin rights needed)."""

import contextlib
import subprocess
import sys
import winreg
from pathlib import Path

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "WinCalendarWidget"


def launch_command() -> str:
    """The command that starts Windar at sign-in: no console window, widget only."""
    exe = Path(sys.executable)
    if getattr(sys, "frozen", False):  # packaged with PyInstaller
        return subprocess.list2cmdline([str(exe), "--background"])
    pythonw = exe.with_name("pythonw.exe")
    return subprocess.list2cmdline(
        [str(pythonw if pythonw.exists() else exe), "-m", "wincal", "--background"]
    )


def is_enabled() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            winreg.QueryValueEx(key, VALUE_NAME)
    except FileNotFoundError:
        return False
    return True


def set_enabled(enabled: bool) -> None:
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            winreg.SetValueEx(key, VALUE_NAME, 0, winreg.REG_SZ, launch_command())
        else:
            with contextlib.suppress(FileNotFoundError):
                winreg.DeleteValue(key, VALUE_NAME)
