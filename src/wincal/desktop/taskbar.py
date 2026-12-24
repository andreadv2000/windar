"""Restart the taskbar: until then, Windows 11 keeps the icon it first drew for a pinned program."""

import logging
import os
import subprocess
import threading
import time
from pathlib import Path

import win32api
import win32con
import win32gui
import win32process

log = logging.getLogger(__name__)

SETTLE_SECONDS = 1.0
"""Time to go through several themes with one restart."""
BACK_SECONDS = 10
_wanted = threading.Event()
_working = threading.Lock()


def restart_soon() -> None:
    """Restart it in the background. More calls in a row make one restart."""
    _wanted.set()
    threading.Thread(target=_work, name="taskbar", daemon=True).start()


def _work() -> None:
    with _working:
        time.sleep(SETTLE_SECONDS)
        if not _wanted.is_set():
            return  # an earlier call's restart was enough
        _wanted.clear()
        try:
            restart()
        except Exception:
            log.exception("Could not restart the taskbar")


def restart() -> bool:
    """Close Explorer, which draws the taskbar; Windows opens it again. False when it was left alone."""
    pid = _shell_process()
    if pid is None:
        log.warning("Taskbar not restarted: Explorer does not draw it")
        return False
    if _is_moving_files():
        log.info("Taskbar not restarted: Explorer is copying or moving files")
        return False
    _stop(pid)
    for _ in range(BACK_SECONDS * 4):
        time.sleep(0.25)
        if _shell_process() not in (None, pid):
            log.info("Taskbar restarted")
            return True
    log.warning("Windows did not bring the taskbar back: starting it")
    _start()
    return True


def _shell_process() -> int | None:
    """The process of the taskbar, when it is Explorer."""
    window = win32gui.FindWindow("Shell_TrayWnd", None)
    if not window:
        return None
    pid = win32process.GetWindowThreadProcessId(window)[1]
    access = win32con.PROCESS_QUERY_INFORMATION | win32con.PROCESS_VM_READ
    try:
        process = win32api.OpenProcess(access, False, pid)
        name = win32process.GetModuleFileNameEx(process, 0)
    except win32api.error:  # it has just closed
        return None
    return pid if Path(name).name.lower() == "explorer.exe" else None


def _is_moving_files() -> bool:
    """Whether Explorer shows the progress of a copy, a move or a deletion."""
    return bool(win32gui.FindWindow("OperationStatusWindow", None))


def _stop(pid: int) -> None:
    # -1, as PowerShell's Stop-Process: with 1, Windows did not open Explorer again.
    win32api.TerminateProcess(win32api.OpenProcess(win32con.PROCESS_TERMINATE, False, pid), -1)


def _start() -> None:
    subprocess.Popen([Path(os.environ["SYSTEMROOT"]) / "explorer.exe"])  # noqa: S603
