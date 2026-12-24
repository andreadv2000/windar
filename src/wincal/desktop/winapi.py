"""Win32 window calls that release the GIL while they run.

Calls like SetWindowPos or SetWindowLong on a window of another thread send it a message and wait for the
reply. pywin32 keeps the GIL during that wait, so when the window's GUI thread is itself running Python
(pywebview builds every window there) and needs the GIL, both threads wait forever: this froze the widget
when Windar started with --background. ctypes releases the GIL for the length of each foreign call, so use
these wrappers from worker threads for any call that can send a message to a window.
"""

import ctypes
from ctypes import wintypes

_user32 = ctypes.WinDLL("user32", use_last_error=True)

_SetWindowPos = _user32.SetWindowPos
_SetWindowPos.argtypes = [
    wintypes.HWND,
    wintypes.HWND,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    wintypes.UINT,
]
_SetWindowPos.restype = wintypes.BOOL

_SetWindowLongPtr = _user32.SetWindowLongPtrW
_SetWindowLongPtr.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
_SetWindowLongPtr.restype = ctypes.c_ssize_t

_ShowWindow = _user32.ShowWindow
_ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
_ShowWindow.restype = wintypes.BOOL

_SetForegroundWindow = _user32.SetForegroundWindow
_SetForegroundWindow.argtypes = [wintypes.HWND]
_SetForegroundWindow.restype = wintypes.BOOL

_SendMessage = _user32.SendMessageW
_SendMessage.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
_SendMessage.restype = wintypes.LPARAM

_SetWindowRgn = _user32.SetWindowRgn
_SetWindowRgn.argtypes = [wintypes.HWND, wintypes.HRGN, wintypes.BOOL]
_SetWindowRgn.restype = ctypes.c_int

_IsZoomed = _user32.IsZoomed
_IsZoomed.argtypes = [wintypes.HWND]
_IsZoomed.restype = wintypes.BOOL

_InternalGetWindowText = _user32.InternalGetWindowText
_InternalGetWindowText.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]


def is_zoomed(hwnd: int) -> bool:
    """Maximized."""
    return bool(_IsZoomed(hwnd))


def window_title(hwnd: int) -> str:
    """Read without asking the window, unlike GetWindowText."""
    text = ctypes.create_unicode_buffer(256)
    _InternalGetWindowText(hwnd, text, len(text))
    return text.value


def set_window_pos(  # noqa: PLR0917 (same arguments as the Win32 call)
    hwnd: int, insert_after: int, x: int, y: int, width: int, height: int, flags: int
) -> bool:
    return bool(_SetWindowPos(hwnd, insert_after, x, y, width, height, flags))


def set_window_long(hwnd: int, index: int, value: int) -> int:
    """Returns the previous value (0 can also mean failure, as with the Win32 call)."""
    return int(_SetWindowLongPtr(hwnd, index, value))


def show_window(hwnd: int, command: int) -> bool:
    """Returns whether the window was visible before (not success), as ShowWindow does."""
    return bool(_ShowWindow(hwnd, command))


def set_foreground_window(hwnd: int) -> bool:
    """False when Windows refuses (another app has the foreground lock)."""
    return bool(_SetForegroundWindow(hwnd))


def send_message(hwnd: int, message: int, wparam: int, lparam: int) -> int:
    return int(_SendMessage(hwnd, message, wparam, lparam))


def set_window_region(hwnd: int, region: int, redraw: bool) -> bool:
    """On success the system owns the region: do not delete it afterwards."""
    return bool(_SetWindowRgn(hwnd, region, redraw))
