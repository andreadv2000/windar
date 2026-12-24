"""Floating windows opened from the widget: the details of an event or task.

They are ordinary top-level windows (focusable, above other apps while in use), frameless and
see-through like the widget, placed next to it at the height of what was clicked. One window per
kind: opening a kind again replaces it.
"""

import json
import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import webview
import win32api
import win32con
import win32gui

from .. import ui
from . import pinning, shape, winapi

log = logging.getLogger(__name__)

GAP = 12  # logical pixels between the widget and a popup


@dataclass(frozen=True)
class PopupKind:
    title: str
    width: int
    """Logical pixels, including the 6 px transparent margin around the card."""
    height: int


def fit_taller(y: int, height: int, wanted: int, top: int, bottom: int) -> tuple[int, int] | None:
    """A window at `y`, `height` tall, made `wanted` tall (at most the screen's `top`..`bottom`): the new y
    and height, moved up only as far as needed to stay on screen; None when it is tall enough already."""
    new_height = min(wanted, bottom - top)
    if new_height <= height:
        return None
    return min(max(y, top), bottom - new_height), new_height


KINDS = {
    "details": PopupKind("Details", 392, 420),
}


class Popup:
    """One floating window and its click region."""

    def __init__(self, kind: str, window: Any, title: str, top: float | None) -> None:  # noqa: ANN401
        self.kind = kind
        self.window = window
        self.title = title
        self.top = top
        """Where to align the popup: logical pixels from the widget's top (None: the widget's top)."""
        self.shape = shape.WindowShape()


class PopupHandle:
    """What a popup's bridge holds: it is built before its window exists, then bound to it."""

    def __init__(self) -> None:
        self._popup: Popup | None = None

    def bind(self, popup: Popup) -> None:
        self._popup = popup

    @property
    def popup(self) -> Popup:
        if self._popup is None:
            raise RuntimeError("The popup window is not ready yet")
        return self._popup

    def set_shape(self, rects: list[shape.Rect]) -> None:
        pinning.make_thread_dpi_aware()  # rects are physical pixels
        self.popup.shape.set(rects)


# Builds the bridge object of a popup window.
ApiFactory = Callable[[PopupHandle], object]


class Popups:
    def __init__(
        self,
        make_api: ApiFactory,
        anchor: Callable[[], int],
        dev: bool,
        settings: Callable[[], dict[str, Any]] = dict,
    ) -> None:
        self._make_api = make_api
        self._anchor = anchor  # the widget's window handle, to place popups beside it
        self._dev = dev
        self._settings = settings  # for the pages
        self._lock = threading.Lock()
        self._open: dict[str, Popup] = {}

    def is_open(self) -> bool:
        with self._lock:
            return bool(self._open)

    def open(self, kind: str, params: dict[str, str] | None = None, top: float | None = None) -> None:
        spec = KINDS[kind]
        view = {"view": kind, **(params or {})}
        with self._lock:
            old = self._open.pop(kind, None)
        if old is not None:
            old.window.destroy()
        title = f"Windar - {spec.title}"
        handle = PopupHandle()
        window = webview.create_window(
            title,
            url=ui.dev_url(view) if self._dev else None,
            html=None if self._dev else ui.ui_html(view, self._settings()),
            js_api=self._make_api(handle),
            width=spec.width,
            height=spec.height,
            resizable=False,
            frameless=True,
            easy_drag=False,
            transparent=True,
        )
        if window is None:
            raise RuntimeError("pywebview could not create the window")
        popup = Popup(kind, window, title, top)
        handle.bind(popup)
        window.events.shown += lambda: self._on_shown(popup, spec)
        window.events.closed += lambda: self._forget(popup)
        with self._lock:
            self._open[kind] = popup

    def grow(self, handle: PopupHandle, height: float) -> None:
        """Make a popup `height` logical pixels tall (for its edit form), moving it up if the screen
        needs it. It never shrinks: the details close once the form is done."""
        popup = handle.popup
        pinning.make_thread_dpi_aware()
        hwnd = pinning.find_own_window(popup.title)
        if not hwnd:
            return
        x, y, right_edge, bottom_edge = win32gui.GetWindowRect(hwnd)
        monitor = win32api.MonitorFromPoint((x, y), win32con.MONITOR_DEFAULTTONEAREST)
        _, top, _, bottom = win32api.GetMonitorInfo(monitor)["Work"]
        fitted = fit_taller(y, bottom_edge - y, round(height * pinning.window_scale(hwnd)), top, bottom)
        if fitted is None:
            return
        y, new_height = fitted
        winapi.set_window_pos(hwnd, 0, x, y, right_edge - x, new_height, win32con.SWP_NOZORDER)

    def close(self, handle: PopupHandle) -> None:
        self._forget(handle.popup)
        handle.popup.window.destroy()

    def close_all(self) -> None:
        with self._lock:
            popups = list(self._open.values())
            self._open.clear()
        for popup in popups:
            popup.window.destroy()

    def send_settings(self, settings: dict[str, Any]) -> None:
        """New settings, for the windows that are open; later ones get them when they are made."""
        with self._lock:
            popups = list(self._open.values())
        for popup in popups:
            try:
                popup.window.evaluate_js(
                    f"window.__windarSettings && window.__windarSettings({json.dumps(settings)})"
                )
            except Exception:  # it may be closing just now: the setting itself is saved
                log.warning("Could not send the settings to the popup %r", popup.title, exc_info=True)

    def _forget(self, popup: Popup) -> None:
        with self._lock:
            if self._open.get(popup.kind) is popup:
                del self._open[popup.kind]

    def _on_shown(self, popup: Popup, spec: PopupKind) -> None:
        pinning.make_thread_dpi_aware()
        hwnd = pinning.find_own_window(popup.title)
        if not hwnd:
            log.error("Popup window %r not found", popup.title)
            return
        x, y, width, height = self._place(hwnd, spec, popup.top)
        winapi.set_window_pos(hwnd, 0, x, y, width, height, win32con.SWP_NOZORDER)
        shape.make_transparent(hwnd)
        popup.shape.attach(hwnd)
        if not winapi.set_foreground_window(hwnd):
            log.debug("Could not bring %r to the front", popup.title)

    def _place(self, hwnd: int, spec: PopupKind, top_offset: float | None) -> tuple[int, int, int, int]:
        """Beside the widget (left if there is room, else right), at `top_offset` below its top, on the
        same screen."""
        scale = pinning.window_scale(hwnd)
        width, gap = round(spec.width * scale), round(GAP * scale)
        anchor = self._anchor()
        a_left, a_top, a_right, _ = win32gui.GetWindowRect(anchor) if anchor else (0, 0, 0, 0)
        monitor = win32api.MonitorFromPoint((a_left, a_top), win32con.MONITOR_DEFAULTTONEAREST)
        left, top, right, bottom = win32api.GetMonitorInfo(monitor)["Work"]
        height = min(round(spec.height * scale), bottom - top)
        x = a_left - gap - width if a_left - gap - width >= left else a_right + gap
        x = min(max(x, left), right - width)
        anchor_y = a_top + round((top_offset or 0) * scale)
        y = min(max(anchor_y, top), bottom - height)
        return x, y, width, height
