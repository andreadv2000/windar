"""One global shortcut: keys that work in any program."""

import ctypes
import logging
import queue
import re
import threading
from collections.abc import Callable
from ctypes import wintypes

import win32con

from ..config import SHORTCUT

log = logging.getLogger(__name__)

_MODIFIERS = {
    "Ctrl": win32con.MOD_CONTROL,
    "Alt": win32con.MOD_ALT,
    "Shift": win32con.MOD_SHIFT,
    "Win": win32con.MOD_WIN,
}
_MOD_NOREPEAT = 0x4000
_CHANGE = win32con.WM_APP + 1
_ID = 1
_ANSWER_TIMEOUT_S = 5

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
_user32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]


def parse(shortcut: str) -> tuple[int, int]:
    """The modifiers and the key code. Shift alone does not make a shortcut: it is needed for typing."""
    if not re.fullmatch(SHORTCUT, shortcut):
        raise ValueError(f"Not a shortcut: {shortcut!r}")
    *names, key = shortcut.split("+")
    if set(names) == {"Shift"}:
        raise ValueError("A shortcut needs Ctrl, Alt or Win")
    if key == "Space":
        code = win32con.VK_SPACE
    else:
        code = ord(key) if len(key) == 1 else win32con.VK_F1 + int(key[1:]) - 1
    modifiers = 0
    for name in names:
        modifiers |= _MODIFIERS[name]
    return modifiers, code


class Hotkey:
    """Windows ties a hotkey to the thread that asked for it: this one waits for the keys."""

    def __init__(self, on_press: Callable[[], None]) -> None:
        self._on_press = on_press
        self._ready = threading.Event()
        self._answers: queue.Queue[bool] = queue.Queue()
        self._wanted: tuple[int, int] | None = None
        self._lock = threading.Lock()
        self._thread = threading.Thread(target=self._run, name="windar-hotkey", daemon=True)
        self._thread.start()
        self._ready.wait(_ANSWER_TIMEOUT_S)

    def set(self, shortcut: str) -> bool:
        """Use these keys from now on ("" = none). False when another program has them."""
        with self._lock:
            self._wanted = parse(shortcut) if shortcut else None
            _user32.PostThreadMessageW(self._thread.native_id, _CHANGE, 0, 0)
            try:
                return self._answers.get(timeout=_ANSWER_TIMEOUT_S)
            except queue.Empty:
                log.exception("The shortcut thread does not answer")
                return False

    def _run(self) -> None:
        message = wintypes.MSG()
        _user32.PeekMessageW(ctypes.byref(message), None, 0, 0, 0)  # makes this thread's message queue
        self._ready.set()
        while _user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            if message.message == win32con.WM_HOTKEY:
                try:
                    self._on_press()
                except Exception:
                    log.exception("Shortcut failed")
            elif message.message == _CHANGE:
                _user32.UnregisterHotKey(None, _ID)
                wanted = self._wanted
                self._answers.put(
                    wanted is None
                    or bool(_user32.RegisterHotKey(None, _ID, wanted[0] | _MOD_NOREPEAT, wanted[1]))
                )
