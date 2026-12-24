"""Keep the widget on the desktop: behind other windows, out of the taskbar, visible with Win+D.

How: the window is *owned* by the desktop window (the one hosting SHELLDLL_DefView). Windows keeps owned
windows above their owner, so "Show desktop" brings the widget up with the desktop instead of hiding it.
It also gets the tool-window style (no taskbar button, no Alt+Tab entry) and is pushed to the bottom of the
z-order whenever it loses focus, so clicking it never leaves it covering other apps.
"""

import contextlib
import ctypes
import logging
import os
import threading
from collections.abc import Callable

import win32con
import win32gui
import win32process

from . import winapi

log = logging.getLogger(__name__)

GWLP_HWNDPARENT = -8  # owner window
_BOTTOM_FLAGS = win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOACTIVATE
_KEEP_DOWN_INTERVAL_S = 0.5
_REFRESH_EVERY_TICKS = 6  # 3 s


def desktop_host() -> int:
    """The window that hosts the desktop icons: Progman, or a WorkerW after wallpaper changes."""
    found = 0

    def visit(hwnd: int, _: object) -> bool:
        nonlocal found
        if win32gui.FindWindowEx(hwnd, 0, "SHELLDLL_DefView", None):
            found = hwnd
            return False
        return True

    # EnumWindows reports an "error" when the callback stops it early.
    with contextlib.suppress(win32gui.error):
        win32gui.EnumWindows(visit, None)
    return found or win32gui.FindWindow("Progman", None)


_SYSTEM_AWARE = ctypes.c_void_p(-2)  # DPI_AWARENESS_CONTEXT handles are pointer-sized
_user32 = ctypes.windll.user32
_user32.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
_user32.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
_user32.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p


def make_process_dpi_aware() -> None:
    """Call before pywebview starts: the widget window is created system-DPI-aware, in physical pixels."""
    if not _user32.SetProcessDpiAwarenessContext(_SYSTEM_AWARE):
        log.debug("DPI awareness already set for this process")


def make_thread_dpi_aware() -> None:
    """DPI awareness is also per thread, and pywebview's worker threads can start unaware: Win32 would then
    report and take 96-DPI coordinates. Call at the start of every thread that sizes or shapes the window."""
    _user32.SetThreadDpiAwarenessContext(_SYSTEM_AWARE)


def window_scale(hwnd: int) -> float:
    """Display scale of the window's monitor (1.25 for 125 %). Call from a DPI-aware thread."""
    return float(_user32.GetDpiForWindow(hwnd)) / 96 or 1.0


def find_own_window(title: str) -> int:
    """Top-level window of this process with the given title (0 if none)."""
    found = 0
    pid = os.getpid()

    def visit(hwnd: int, _: object) -> bool:
        nonlocal found
        if winapi.window_title(hwnd) == title and win32process.GetWindowThreadProcessId(hwnd)[1] == pid:
            found = hwnd
            return False
        return True

    with contextlib.suppress(win32gui.error):
        win32gui.EnumWindows(visit, None)
    return found


def pin_to_desktop(hwnd: int) -> bool:
    """Returns True when the desktop owner was set; the tool-window style is applied either way."""
    ex_style = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
    ex_style = (ex_style | win32con.WS_EX_TOOLWINDOW) & ~win32con.WS_EX_APPWINDOW
    winapi.set_window_long(hwnd, win32con.GWL_EXSTYLE, ex_style)

    host = desktop_host()
    if host:
        winapi.set_window_long(hwnd, GWLP_HWNDPARENT, host)
    else:
        log.warning("Desktop window not found: the widget will not stay visible with Win+D")
    send_to_bottom(hwnd)
    return bool(host)


def repin_if_orphaned(hwnd: int) -> bool:
    """Pin the widget again if its desktop owner is gone. Returns True when it was pinned again.

    When Explorer restarts, its desktop window is destroyed and Windows resets our owner to 0. The new
    desktop window can take a moment to appear: until then this does nothing, so call it regularly."""
    if win32gui.GetWindow(hwnd, win32con.GW_OWNER) or not desktop_host():
        return False
    pin_to_desktop(hwnd)
    return bool(win32gui.GetWindow(hwnd, win32con.GW_OWNER))


def send_to_bottom(hwnd: int) -> None:
    winapi.set_window_pos(hwnd, win32con.HWND_BOTTOM, 0, 0, 0, 0, _BOTTOM_FLAGS)


class KeepDown:
    """Background thread: whenever the widget is not the active window, keep it at the bottom.

    It also pins the widget again after Explorer restarts, and runs `refresh(hwnd)` every few seconds, for
    window settings Windows can drop later on (DWM forgets the see-through frame after some display, theme
    or session changes)."""

    def __init__(
        self,
        hwnd: int,
        refresh: Callable[[int], object] = lambda _hwnd: None,
        paused: Callable[[], bool] = lambda: False,
    ) -> None:
        """`paused`: while True the widget may stay above other windows (slid out from the screen edge)."""
        self._hwnd = hwnd
        self._refresh = refresh
        self._paused = paused
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="wincal-keepdown", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _run(self) -> None:
        make_thread_dpi_aware()
        was_active = False
        ticks = 0
        while not self._stop.wait(_KEEP_DOWN_INTERVAL_S):
            if not win32gui.IsWindow(self._hwnd):
                return
            if repin_if_orphaned(self._hwnd):
                log.info("Window %#x pinned again: its desktop owner was gone", self._hwnd)
            ticks += 1
            if ticks % _REFRESH_EVERY_TICKS == 0:
                self._refresh(self._hwnd)
            active = win32gui.GetForegroundWindow() == self._hwnd
            if was_active and not active and not self._paused():
                send_to_bottom(self._hwnd)
            was_active = active
