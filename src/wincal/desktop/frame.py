"""The main window's frame: a real Windows one, whose title bar the page draws.

The window keeps the styles of a normal window, so Windows itself moves, sizes, snaps, maximizes and animates
it. Only the caption is taken away: WM_NCCALCSIZE gives its height to the page. The WebView covers the
window and belongs to another process, so the two places Windows must ask about (the top edge, and the
Maximize button for the Snap layouts) are covered by small windows of ours that pass the question on.
"""

import ctypes
import logging
import threading
from collections.abc import Callable
from ctypes import wintypes

import win32con

log = logging.getLogger(__name__)

Box = tuple[int, int, int, int]
"""left, top, right, bottom."""

HTMAXBUTTON = 9
_TOP_EDGE = 5
"""Logical pixels at the top of the window that resize it; the other edges are outside what is drawn."""
_CORNER = 16
_BUTTON_MESSAGES = frozenset(
    {win32con.WM_NCLBUTTONDOWN, win32con.WM_NCLBUTTONDBLCLK, win32con.WM_NCLBUTTONUP}
)
_WM_NCMOUSEMOVE = 0x00A0
_WM_NCMOUSELEAVE = 0x02A2
_WM_DWMCOLORIZATIONCOLORCHANGED = 0x0320
_THEME_MESSAGES = frozenset({win32con.WM_SETTINGCHANGE, _WM_DWMCOLORIZATIONCOLORCHANGED, 0x031A})
_TME_LEAVE, _TME_NONCLIENT = 0x2, 0x10
_CLASS_NAME = "WindarHitArea"
_CS_DBLCLKS = 0x0008
_WS_EX_NOREDIRECTIONBITMAP = 0x00200000
_SEE_THROUGH = win32con.WS_EX_LAYERED | _WS_EX_NOREDIRECTIONBITMAP
"""No surface of their own: with one, never painted, our small windows hide the page (a black button)."""
_THEME_DELAY_S = 0.4

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_comctl32 = ctypes.WinDLL("comctl32")
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_LRESULT = ctypes.c_ssize_t
_SUBCLASSPROC = ctypes.WINFUNCTYPE(
    _LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM, ctypes.c_size_t, ctypes.c_size_t
)
_WNDPROC = ctypes.WINFUNCTYPE(_LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)


class _WndClass(ctypes.Structure):
    _fields_ = [
        ("style", wintypes.UINT),
        ("lpfnWndProc", _WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HANDLE),
        ("hCursor", wintypes.HANDLE),
        ("hbrBackground", wintypes.HANDLE),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
    ]


class _WindowPos(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("hwndInsertAfter", wintypes.HWND),
        ("x", ctypes.c_int),
        ("y", ctypes.c_int),
        ("cx", ctypes.c_int),
        ("cy", ctypes.c_int),
        ("flags", wintypes.UINT),
    ]


class _TrackMouseEvent(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("hwndTrack", wintypes.HWND),
        ("dwHoverTime", wintypes.DWORD),
    ]


class _MonitorInfo(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", wintypes.RECT),
        ("rcWork", wintypes.RECT),
        ("dwFlags", wintypes.DWORD),
    ]


_comctl32.SetWindowSubclass.argtypes = [wintypes.HWND, _SUBCLASSPROC, ctypes.c_size_t, ctypes.c_size_t]
_comctl32.DefSubclassProc.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
_comctl32.DefSubclassProc.restype = _LRESULT
_user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
_user32.DefWindowProcW.restype = _LRESULT
_user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
_user32.CreateWindowExW.argtypes = [
    wintypes.DWORD,
    wintypes.LPCWSTR,
    wintypes.LPCWSTR,
    wintypes.DWORD,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    wintypes.HWND,
    wintypes.HMENU,
    wintypes.HINSTANCE,
    wintypes.LPVOID,
]
_user32.CreateWindowExW.restype = wintypes.HWND
_user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, *[ctypes.c_int] * 4, wintypes.UINT]
_user32.SetLayeredWindowAttributes.argtypes = [
    wintypes.HWND,
    wintypes.COLORREF,
    wintypes.BYTE,
    wintypes.DWORD,
]
_user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
_user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
_user32.IsZoomed.argtypes = [wintypes.HWND]
_user32.GetDpiForWindow.argtypes = [wintypes.HWND]
_user32.MonitorFromRect.argtypes = [ctypes.POINTER(wintypes.RECT), wintypes.DWORD]
_user32.MonitorFromRect.restype = wintypes.HMONITOR
_user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(_MonitorInfo)]
_user32.TrackMouseEvent.argtypes = [ctypes.POINTER(_TrackMouseEvent)]
_user32.RegisterClassW.argtypes = [ctypes.POINTER(_WndClass)]
_kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
_kernel32.GetModuleHandleW.restype = wintypes.HMODULE


def hit_test(point: tuple[int, int], window: Box, button: Box | None, *, scale: float, zoomed: bool) -> int:
    """What is at `point` (screen pixels) where our small windows are: the Maximize button (`button`, from
    the window's top left), the top edge or one of its corners; 0 = anything else."""
    x, y = point
    left, top, right, _ = window
    in_button = button is not None and button[0] <= x - left < button[2] and button[1] <= y - top < button[3]
    if not zoomed and top <= y < top + round(_TOP_EDGE * scale):
        corner = round(_CORNER * scale)
        if x < left + corner:
            return win32con.HTTOPLEFT
        return win32con.HTTOPRIGHT if x >= right - corner else win32con.HTTOP
    return HTMAXBUTTON if in_button else 0


def _transparent_proc(hwnd: int, message: int, wparam: int, lparam: int) -> int:
    """Our small windows: nothing is drawn, and the window under them answers for the mouse."""
    if message == win32con.WM_NCHITTEST:
        return win32con.HTTRANSPARENT
    if message == win32con.WM_ERASEBKGND:
        return 1
    return int(_user32.DefWindowProcW(hwnd, message, wparam, lparam))


_transparent_callback = _WNDPROC(_transparent_proc)  # Windows keeps calling it: never collected


def _screen_point(lparam: int) -> tuple[int, int]:
    return ctypes.c_short(lparam & 0xFFFF).value, ctypes.c_short((lparam >> 16) & 0xFFFF).value


class NativeFrame:
    """The frame of one window. Everything but `set_button` runs on the window's own thread."""

    def __init__(
        self,
        on_button: Callable[[str], None] = lambda _state: None,
        on_theme: Callable[[], None] = lambda: None,
    ) -> None:
        """`on_button`: the mouse on the Maximize button, which the page no longer sees: "hover", "press" or
        "" when it leaves. `on_theme`: colors, contrast or regional formats changed in Windows."""
        self._on_button = on_button
        self._on_theme = on_theme
        self._hwnd = 0
        self._button: Box | None = None
        self._button_state = ""
        self._areas: tuple[int, int] = (0, 0)
        self._moved = 0  # inside this many WM_WINDOWPOSCHANGED
        self._callback = _SUBCLASSPROC(self._proc)
        self._theme_timer: threading.Timer | None = None

    def attach(self, hwnd: int) -> bool:
        """Take over the frame of a window that is not shown yet."""
        self._hwnd = hwnd
        if not _comctl32.SetWindowSubclass(hwnd, self._callback, 1, 0):
            log.error("Could not take over the main window's frame")
            return False
        instance = _kernel32.GetModuleHandleW(None)
        window_class = _WndClass(
            style=_CS_DBLCLKS,
            lpfnWndProc=_transparent_callback,
            hInstance=instance,
            lpszClassName=_CLASS_NAME,
        )
        _user32.RegisterClassW(ctypes.byref(window_class))  # fails when it is there already: the same class
        style = win32con.WS_CHILD | win32con.WS_VISIBLE | win32con.WS_CLIPSIBLINGS
        top, button = (
            _user32.CreateWindowExW(
                _SEE_THROUGH, _CLASS_NAME, None, style, 0, 0, 0, 0, hwnd, None, instance, None
            )
            or 0
            for _ in range(2)
        )
        self._areas = (top, button)
        if not (top and button):
            log.warning("No Snap layouts or top edge: their windows could not be made")
        for area in filter(None, self._areas):  # a layered window is not there until it has an opacity
            _user32.SetLayeredWindowAttributes(area, 0, 255, win32con.LWA_ALPHA)
        flags = win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOZORDER | win32con.SWP_NOACTIVATE
        _user32.SetWindowPos(hwnd, None, 0, 0, 0, 0, flags | win32con.SWP_FRAMECHANGED)
        return True

    def set_button(self, box: Box | None) -> None:
        """Where the page draws its Maximize button, in physical pixels from the window's client area."""
        self._button = box
        if self._hwnd:
            self._place()

    def _place(self) -> None:
        """Our small windows over the top edge and the button, above the page."""
        top, button = self._areas
        client = wintypes.RECT()
        _user32.GetClientRect(self._hwnd, ctypes.byref(client))
        flags = win32con.SWP_NOACTIVATE | win32con.SWP_ASYNCWINDOWPOS
        if top:
            height = 0 if _user32.IsZoomed(self._hwnd) else round(_TOP_EDGE * self._scale())
            _user32.SetWindowPos(top, win32con.HWND_TOP, 0, 0, client.right, height, flags)
        if button:
            x1, y1, x2, y2 = self._button or (0, 0, 0, 0)
            _user32.SetWindowPos(button, win32con.HWND_TOP, x1, y1, x2 - x1, y2 - y1, flags)

    def _scale(self) -> float:
        return (_user32.GetDpiForWindow(self._hwnd) or 96) / 96

    # ---- messages -----------------------------------------------------------------------------------

    def _proc(self, hwnd: int, message: int, wparam: int, lparam: int, _id: int, _data: int) -> int:
        try:
            answer = self._handle(hwnd, message, wparam, lparam)
        except Exception:  # an exception cannot cross into Windows
            log.exception("Frame message %#x failed", message)
            answer = None
        if answer is not None:
            return answer
        moved = message == win32con.WM_WINDOWPOSCHANGED
        self._moved += moved
        try:
            result = int(_comctl32.DefSubclassProc(hwnd, message, wparam, lparam))
        finally:
            self._moved -= moved
        if message == win32con.WM_SIZE:
            self._place()
        return result

    def _handle(self, hwnd: int, message: int, wparam: int, lparam: int) -> int | None:
        """The answer to a message; None = what Windows does by itself."""
        if message == win32con.WM_NCCALCSIZE and wparam:
            return self._client_area(hwnd, wparam, lparam)
        if message == win32con.WM_NCHITTEST:
            return self._hit(hwnd, lparam)
        if message == win32con.WM_WINDOWPOSCHANGING and self._moved:
            # Windows Forms, hearing that the window was restored, sizes it again and adds a caption's height.
            place = ctypes.cast(lparam, ctypes.POINTER(_WindowPos)).contents
            place.flags |= win32con.SWP_NOSIZE | win32con.SWP_NOMOVE
        elif message == _WM_NCMOUSEMOVE:
            self._set_state("hover" if wparam == HTMAXBUTTON and not self._button_state else None, wparam)
        elif message == _WM_NCMOUSELEAVE:
            self._set_state("", wparam)
        elif message in _BUTTON_MESSAGES and wparam == HTMAXBUTTON:
            self._click(hwnd, message)
            return 0  # else Windows draws an old button of its own there
        elif message in _THEME_MESSAGES:
            self._theme_changed()
        return None

    def _client_area(self, hwnd: int, wparam: int, lparam: int) -> int:
        """The page gets the caption's height; the invisible edges at the sides and bottom stay."""
        area = ctypes.cast(lparam, ctypes.POINTER(wintypes.RECT)).contents
        wanted = wintypes.RECT(area.left, area.top, area.right, area.bottom)
        result = int(_comctl32.DefSubclassProc(hwnd, win32con.WM_NCCALCSIZE, wparam, lparam))
        side = area.left - wanted.left
        area.top = wanted.top
        if _user32.IsZoomed(hwnd):
            area.top += side  # a maximized window sticks out of the screen by its edges
            if _taskbar_hides(wanted):
                area.bottom -= 2  # the mouse can still reach the screen's edge
        return result

    def _hit(self, hwnd: int, lparam: int) -> int | None:
        rect, client = wintypes.RECT(), wintypes.RECT()
        _user32.GetWindowRect(hwnd, ctypes.byref(rect))
        _user32.GetClientRect(hwnd, ctypes.byref(client))
        zoomed = bool(_user32.IsZoomed(hwnd))
        side = (rect.right - rect.left - client.right) // 2
        window = (rect.left + side, rect.top + (side if zoomed else 0), rect.right - side, rect.bottom)
        found = hit_test(_screen_point(lparam), window, self._button, scale=self._scale(), zoomed=zoomed)
        return found or None

    def _set_state(self, state: str | None, area: int) -> None:
        if state is None:
            if area == HTMAXBUTTON or not self._button_state:
                return
            state = ""
        if state == self._button_state:
            return
        self._button_state = state
        if state:
            track = _TrackMouseEvent(
                ctypes.sizeof(_TrackMouseEvent), _TME_LEAVE | _TME_NONCLIENT, self._hwnd, 0
            )
            _user32.TrackMouseEvent(ctypes.byref(track))
        self._on_button(state)

    def _click(self, hwnd: int, message: int) -> None:
        if message != win32con.WM_NCLBUTTONUP:
            self._set_state("press", HTMAXBUTTON)
        elif self._button_state == "press":
            self._set_state("", HTMAXBUTTON)
            command = win32con.SC_RESTORE if _user32.IsZoomed(hwnd) else win32con.SC_MAXIMIZE
            _user32.PostMessageW(hwnd, win32con.WM_SYSCOMMAND, command, 0)

    def _theme_changed(self) -> None:
        """Windows sends a burst of these: answer once, away from the window's thread."""
        if self._theme_timer:
            self._theme_timer.cancel()
        self._theme_timer = threading.Timer(_THEME_DELAY_S, self._on_theme)
        self._theme_timer.daemon = True
        self._theme_timer.start()


def _taskbar_hides(rect: wintypes.RECT) -> bool:
    """The taskbar leaves the whole screen to windows: it hides by itself (or there is none)."""
    info = _MonitorInfo(cbSize=ctypes.sizeof(_MonitorInfo))
    monitor = _user32.MonitorFromRect(ctypes.byref(rect), win32con.MONITOR_DEFAULTTONEAREST)
    if not _user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
        return False
    return bytes(info.rcMonitor) == bytes(info.rcWork)
