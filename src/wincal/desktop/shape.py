"""See-through window and click-through gaps.

The page has a transparent background. `make_transparent` lets the desktop show through it (WebView2 draws
with DirectComposition, which a window region or a color key does not affect). `apply_shape` sets a window
region on the cards: it no longer clips what is drawn, but clicks outside the cards reach the desktop.
"""

import ctypes
import logging
import threading
from collections.abc import Sequence

import win32con
import win32gui

from . import winapi

log = logging.getLogger(__name__)

Rect = dict[str, float]

_DWMWA_SYSTEMBACKDROP_TYPE = 38
_DWMSBT_NONE = 1


class _Margins(ctypes.Structure):
    _fields_ = [
        ("left", ctypes.c_int),
        ("right", ctypes.c_int),
        ("top", ctypes.c_int),
        ("bottom", ctypes.c_int),
    ]


def make_transparent(hwnd: int) -> bool:
    """Extend the DWM frame over the whole window ("sheet of glass") with no backdrop material, so pixels
    the page leaves transparent show the desktop, with soft edges and shadows. Returns False on failure."""
    dwmapi = ctypes.windll.dwmapi
    result = dwmapi.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(_Margins(-1, -1, -1, -1)))
    backdrop = ctypes.c_int(_DWMSBT_NONE)
    # Windows 11 only; older systems reject it, which is harmless.
    dwmapi.DwmSetWindowAttribute(
        hwnd, _DWMWA_SYSTEMBACKDROP_TYPE, ctypes.byref(backdrop), ctypes.sizeof(backdrop)
    )
    if result != 0:
        log.warning("DwmExtendFrameIntoClientArea failed: %#x", result & 0xFFFFFFFF)
        return False
    return True


def apply_shape(hwnd: int, rects: Sequence[Rect]) -> None:
    """Clicks land only inside rects {x, y, w, h, r} (physical pixels from the window's top-left)."""
    if not rects:
        return
    region = None
    for rect in rects:
        x1, y1 = round(rect["x"]), round(rect["y"])
        x2, y2 = round(rect["x"] + rect["w"]), round(rect["y"] + rect["h"])
        diameter = round(rect["r"] * 2)
        # CreateRoundRectRgn excludes the right/bottom edge: +1 keeps the card's last pixel.
        piece = win32gui.CreateRoundRectRgn(x1, y1, x2 + 1, y2 + 1, diameter, diameter)  # type: ignore[no-untyped-call]
        if region is None:
            region = piece
        else:
            win32gui.CombineRgn(region, region, piece, win32con.RGN_OR)  # type: ignore[no-untyped-call]
            win32gui.DeleteObject(piece)
    if region is None:
        return
    # After SetWindowRgn succeeds the system owns the region, so detach it from the pywin32 handle
    # (which would otherwise DeleteObject it when garbage collected). On failure the handle still frees it.
    if winapi.set_window_region(hwnd, int(region), True):
        region.Detach()
    else:
        log.warning("SetWindowRgn failed for window %#x", hwnd)


class WindowShape:
    """The click region of one window. Shapes can arrive before the window handle is known."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._hwnd = 0
        self._pending: list[Rect] | None = None

    def set(self, rects: list[Rect]) -> None:
        with self._lock:
            self._pending = rects
            if self._hwnd:
                apply_shape(self._hwnd, rects)

    def attach(self, hwnd: int) -> None:
        with self._lock:
            self._hwnd = hwnd
            if self._pending:
                apply_shape(hwnd, self._pending)
