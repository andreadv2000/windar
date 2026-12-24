"""Keep the widget tucked away past the right edge of its screen; slide it in when the mouse reaches it.

A background thread watches the mouse. When it rests on the screen's right edge, at the widget's height,
the widget slides in (above other windows); when the mouse has been away from it for a moment, it slides
back out. It stays out while `keep_open()` says so (its details window is open) or while a mouse button is
held (the user drags it). Dragging it changes its height on the edge; it always comes back to the edge.
"""

import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

import win32api
import win32con
import win32gui

from . import pinning, winapi

log = logging.getLogger(__name__)

EDGE_PX = 2
"""Logical pixels: how close to the screen's right edge the mouse must be."""
DWELL_S = 0.12
"""How long the mouse must rest on the edge: flicking it to a scroll bar there does not open the widget."""
HIDE_MARGIN = 28
"""Logical pixels the mouse may stray from the widget before it slides away."""
HIDE_DELAY_S = 0.35
SHOW_S = 0.2
HIDE_S = 0.17
TICK_S = 0.025
FRAME_S = 1 / 90

Rect = tuple[int, int, int, int]
_FLAGS_MOVE = win32con.SWP_NOSIZE | win32con.SWP_NOZORDER | win32con.SWP_NOACTIVATE
_FLAGS_ORDER = win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOACTIVATE


def ease_out_cubic(t: float) -> float:
    return 1 - (1 - t) ** 3


def ease_in_cubic(t: float) -> float:
    return t**3


def slide(start: int, end: int, duration: float, ease: Callable[[float], float]) -> list[int]:
    """The x of each frame of a slide from `start` to `end`, ending exactly at `end`."""
    frames = max(1, round(duration / FRAME_S))
    return [round(start + (end - start) * ease(i / frames)) for i in range(1, frames + 1)]


@dataclass(frozen=True)
class Spot:
    """Where the widget goes on its monitor (physical pixels)."""

    shown_x: int
    hidden_x: int
    edge_x: int
    """The monitor's right edge: the mouse must come here."""


def spot(monitor: Rect, work: Rect, width: int, margin: int) -> Spot:
    """Shown: `margin` inside the work area's right side. Hidden: just past the monitor's right edge."""
    return Spot(shown_x=work[2] - width - margin, hidden_x=monitor[2], edge_x=monitor[2])


def touches_edge(cursor: tuple[int, int], edge_x: int, top: int, bottom: int, edge_px: int) -> bool:
    x, y = cursor
    return x >= edge_x - edge_px and top <= y < bottom


def near(cursor: tuple[int, int], rect: Rect, margin: int) -> bool:
    x, y = cursor
    left, top, right, bottom = rect
    return left - margin <= x < right + margin and top - margin <= y < bottom + margin


class EdgeDrawer:
    def __init__(self, hwnd: int, margin: int, keep_open: Callable[[], bool]) -> None:
        """`margin`: logical pixels between the shown widget and the screen's side."""
        self._hwnd = hwnd
        self._margin = margin
        self._keep_open = keep_open
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._revealed = False
        self._monitor = self._find_monitor()
        self._thread = threading.Thread(target=self._run, name="wincal-edge", daemon=True)

    @property
    def revealed(self) -> bool:
        return self._revealed

    def start(self) -> None:
        """Tuck the widget away (at once) and start watching the mouse."""
        pinning.make_thread_dpi_aware()
        with self._lock:
            self._move(self._spot().hidden_x)
            self._hide_if_neighbor()
        self._thread.start()

    def stop(self) -> None:
        """Stop watching and leave the widget shown at the edge, on the desktop as before."""
        self._stop.set()
        pinning.make_thread_dpi_aware()
        with self._lock:
            winapi.show_window(self._hwnd, win32con.SW_SHOWNOACTIVATE)
            self._move(self._spot().shown_x)
            self._lower()
            self._revealed = False

    def shown_x(self) -> int:
        """The x the widget has when out, wherever it is now: what to save as its position."""
        return self._spot().shown_x

    def place(self) -> None:
        """After a size change: back to the edge, out or tucked away as it was."""
        pinning.make_thread_dpi_aware()
        with self._lock:
            target = self._spot()
            self._move(target.shown_x if self._revealed else target.hidden_x)

    # ---- the watching thread ----------------------------------------------------------------------

    def _run(self) -> None:
        pinning.make_thread_dpi_aware()
        on_edge_since: float | None = None
        away_since: float | None = None
        while not self._stop.wait(TICK_S):
            if not win32gui.IsWindow(self._hwnd):
                return
            try:
                cursor = win32api.GetCursorPos()
            except win32api.error:  # e.g. the secure desktop (lock screen, UAC) is showing
                continue
            pressed = win32api.GetAsyncKeyState(win32con.VK_LBUTTON) & 0x8000
            rect = win32gui.GetWindowRect(self._hwnd)
            scale = pinning.window_scale(self._hwnd)
            now = time.monotonic()
            if not self._revealed:
                edge = self._spot().edge_x
                if not pressed and touches_edge(cursor, edge, rect[1], rect[3], round(EDGE_PX * scale)):
                    on_edge_since = on_edge_since or now
                    if now - on_edge_since >= DWELL_S:
                        on_edge_since = None
                        self._reveal()
                else:
                    on_edge_since = None
                continue
            if pressed or self._keep_open() or near(cursor, rect, round(HIDE_MARGIN * scale)):
                away_since = None
                if not pressed:
                    self._back_to_edge(rect)
                continue
            away_since = away_since or now
            if now - away_since >= HIDE_DELAY_S:
                away_since = None
                self._tuck_away()

    def _reveal(self) -> None:
        with self._lock:
            target = self._spot()
            winapi.show_window(self._hwnd, win32con.SW_SHOWNOACTIVATE)
            winapi.set_window_pos(self._hwnd, win32con.HWND_TOPMOST, 0, 0, 0, 0, _FLAGS_ORDER)
            self._revealed = True
            self._animate(target.hidden_x, target.shown_x, SHOW_S, ease_out_cubic)

    def _tuck_away(self) -> None:
        with self._lock:
            target = self._spot()
            x = win32gui.GetWindowRect(self._hwnd)[0]
            self._animate(x, target.hidden_x, HIDE_S, ease_in_cubic)
            self._revealed = False
            self._lower()
            self._hide_if_neighbor()

    def _back_to_edge(self, rect: Rect) -> None:
        """After the user dragged it: keep the new height, return to the side of the screen it is on."""
        monitor = win32api.MonitorFromRect(rect, win32con.MONITOR_DEFAULTTONEAREST)
        with self._lock:
            if monitor != self._monitor:
                self._monitor = monitor
            target = self._spot()
            if abs(rect[0] - target.shown_x) > 1:
                self._animate(rect[0], target.shown_x, SHOW_S, ease_out_cubic)

    # ---- helpers ----------------------------------------------------------------------------------

    def _find_monitor(self) -> int:
        rect = win32gui.GetWindowRect(self._hwnd)
        return int(win32api.MonitorFromRect(rect, win32con.MONITOR_DEFAULTTONEAREST))

    def _spot(self) -> Spot:
        info = win32api.GetMonitorInfo(self._monitor)
        left, _, right, _ = win32gui.GetWindowRect(self._hwnd)
        margin = round(self._margin * pinning.window_scale(self._hwnd))
        return spot(info["Monitor"], info["Work"], right - left, margin)

    def _move(self, x: int) -> None:
        y = win32gui.GetWindowRect(self._hwnd)[1]
        winapi.set_window_pos(self._hwnd, 0, x, y, 0, 0, _FLAGS_MOVE)

    def _animate(self, start: int, end: int, duration: float, ease: Callable[[float], float]) -> None:
        for x in slide(start, end, duration, ease):
            self._move(x)
            time.sleep(FRAME_S)

    def _lower(self) -> None:
        winapi.set_window_pos(self._hwnd, win32con.HWND_NOTOPMOST, 0, 0, 0, 0, _FLAGS_ORDER)
        pinning.send_to_bottom(self._hwnd)

    def _hide_if_neighbor(self) -> None:
        """Past the edge the widget would show on a monitor to the right: hide it there instead."""
        info = win32api.GetMonitorInfo(self._monitor)
        right, top, bottom = info["Monitor"][2], info["Monitor"][1], info["Monitor"][3]
        if win32api.MonitorFromPoint((right + 1, (top + bottom) // 2), win32con.MONITOR_DEFAULTTONULL):
            winapi.show_window(self._hwnd, win32con.SW_HIDE)
