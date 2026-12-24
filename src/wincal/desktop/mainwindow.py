"""The main Windar window: a normal app window (taskbar, Alt+Tab) with the Day, Week, Month and Year views.

The page draws its title bar and window buttons; Windows does the rest (see frame.py). Made hidden at start-up
and shown on demand; closing it only hides it, the widget keeps running.
"""

import json
import logging
import threading
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

import webview
import win32api
import win32con
import win32gui

from .. import ui
from ..config import MainWindowState, Theme, load_state, save_window_state
from ..i18n import tr
from . import pinning, theme, winapi
from .frame import NativeFrame

log = logging.getLogger(__name__)

TITLE = "Windar"
DEFAULT_SIZE = (1280, 820)
MIN_SIZE = (880, 600)
"""Logical pixels."""
CONTROLS = frozenset({"minimize", "maximize", "close"})
_SAVE_DELAY_S = 0.6


def _work_area(rect: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    """The work area (screen minus taskbar) of the monitor holding most of `rect`."""
    monitor = win32api.MonitorFromRect(rect, win32con.MONITOR_DEFAULTTONEAREST)
    left, top, right, bottom = win32api.GetMonitorInfo(monitor)["Work"]
    return left, top, right, bottom


def initial_rect(
    state: MainWindowState, work: tuple[int, int, int, int], scale: float
) -> tuple[int, int, int, int]:
    """Where to show the window: its saved frame kept on screen, or centred at the default size."""
    left, top, right, bottom = work
    min_w, min_h = round(MIN_SIZE[0] * scale), round(MIN_SIZE[1] * scale)
    if state.x is not None and state.y is not None and state.width and state.height:
        width = min(max(state.width, min_w), right - left)
        height = min(max(state.height, min_h), bottom - top)
        x = min(max(state.x, left), right - width)
        y = min(max(state.y, top), bottom - height)
        return x, y, x + width, y + height
    width = min(round(DEFAULT_SIZE[0] * scale), right - left)
    height = min(round(DEFAULT_SIZE[1] * scale), bottom - top)
    x = left + (right - left - width) // 2
    y = top + (bottom - top - height) // 2
    return x, y, x + width, y + height


def _normal_rect(hwnd: int) -> tuple[int, int, int, int]:
    """The window's frame when it is not maximized, minimized or snapped, in screen pixels."""
    left, top, right, bottom = win32gui.GetWindowPlacement(hwnd)[4]
    # A placement counts from the work area, which starts elsewhere with the taskbar at the left or top.
    monitor = win32api.GetMonitorInfo(win32api.MonitorFromRect((left, top, right, bottom), 2))
    dx, dy = (monitor["Work"][i] - monitor["Monitor"][i] for i in (0, 1))
    return left + dx, top + dy, right + dx, bottom + dy


class MainWindow:
    def __init__(
        self,
        api: object,
        state_path: Path,
        icon_path: Path | None,
        dev: bool,
        *,
        settings: dict[str, Any] | None = None,
        on_windows_change: Callable[[], None] = lambda: None,
    ) -> None:
        """`on_windows_change`: colors or regional formats changed in Windows' own Settings."""
        self._on_windows_change = on_windows_change
        self._state_path = state_path
        self._icon_path = icon_path
        self._icons: dict[tuple[Path, int], int] = {}
        """Loaded icons by file and size, so that changing theme back and forth loads each once."""
        self._state = load_state(state_path, MainWindowState)
        self._lock = threading.Lock()
        self._hwnd = 0
        self._loaded = False
        self._pending: list[str] = []
        """Scripts for the page, waiting until it is there."""
        self._maximized = False
        self._theme: Theme = (settings or {}).get("theme", "system")
        self._frame = NativeFrame(on_button=self._send_button, on_theme=self._windows_changed)
        self._save_timer: threading.Timer | None = None
        self._quitting = False
        view = {"view": "app"}
        window = webview.create_window(
            TITLE,
            url=ui.dev_url(view) if dev else None,
            html=None if dev else ui.ui_html(view, settings),
            js_api=api,
            width=DEFAULT_SIZE[0],
            height=DEFAULT_SIZE[1],
            min_size=MIN_SIZE,
            resizable=True,
            frameless=False,  # frame.py takes the title bar away, and leaves Windows the rest
            easy_drag=False,
            hidden=True,
            background_color=theme.window_background(self._theme),
        )
        if window is None:
            raise RuntimeError("pywebview could not create the main window")
        self.window: Any = window
        window.events.before_show += self._before_show
        window.events.shown += self._on_shown
        window.events.loaded += self._on_loaded
        window.events.moved += self._on_frame_changed
        window.events.resized += self._on_frame_changed
        window.events.closing += self._on_closing

    # ---- showing --------------------------------------------------------------------------------

    def show(self) -> None:
        """Bring the window up: from the tray, a second launch or a notification."""
        self.window.show()
        if self._hwnd:
            if win32gui.IsIconic(self._hwnd):
                winapi.show_window(self._hwnd, win32con.SW_RESTORE)
            if not winapi.set_foreground_window(self._hwnd):
                log.debug("Windows refused to bring the main window to the front")

    def show_day(self, day: date) -> None:
        """Open the window on `day` (a notification's "Open")."""
        self._ask_page("ShowDay", day.isoformat())

    def run(self, action: str, detail: dict[str, Any] | None = None) -> None:
        """Bring the window up and let the page do what a command asks for: "new-event", "import"..."""
        self._ask_page("Command", {"action": action, **(detail or {})})

    def _ask_page(self, function: str, value: object) -> None:
        with self._lock:
            self._pending.append(
                f"window.__windar{function} && window.__windar{function}({json.dumps(value)})"
            )
        self.show()
        self._send_pending()

    def notify_changed(self, _day: str | None) -> None:
        """Data changed elsewhere (the widget): reload, without moving the view."""
        self._evaluate("window.__wincalChanged && window.__wincalChanged(null)")

    def send_settings(self, settings: dict[str, Any]) -> None:
        self._theme = settings["theme"]
        self._set_background(theme.window_background(self._theme))
        self._evaluate(f"window.__windarSettings && window.__windarSettings({json.dumps(settings)})")

    def set_icon(self, path: Path) -> None:
        """The icon on the taskbar and in Alt+Tab, after a change of theme."""
        self._icon_path = path
        if self._hwnd:
            self._set_icon(self._hwnd)

    def _set_background(self, color: str) -> None:
        """pywebview has no call for it once the window exists."""
        form = self.window.native
        if form is None:
            return
        from System import Action  # noqa: PLC0415  # .NET, there once pywebview runs
        from System.Drawing import ColorTranslator  # noqa: PLC0415

        def apply() -> None:
            form.BackColor = form.browser.webview.DefaultBackgroundColor = ColorTranslator.FromHtml(color)

        form.BeginInvoke(Action(apply))

    def refresh(self) -> None:
        self._evaluate("window.__wincalRefresh && window.__wincalRefresh()")

    def quit(self) -> None:
        self._quitting = True
        self.window.destroy()

    # ---- what the page asks for -------------------------------------------------------------------

    def control(self, action: str) -> None:
        if action not in CONTROLS:
            raise ValueError(f"Unknown window action {action!r}")
        pinning.make_thread_dpi_aware()
        if action == "minimize":
            self.window.minimize()
        elif action == "close":
            self.window.hide()
        elif action == "maximize":
            self.toggle_maximized()

    def toggle_maximized(self) -> None:
        """Fill the work area, or go back to the previous frame, as the button of any window."""
        if self._hwnd:
            command = win32con.SC_RESTORE if self._maximized else win32con.SC_MAXIMIZE
            winapi.send_message(self._hwnd, win32con.WM_SYSCOMMAND, command, 0)

    def set_maximize_button(self, left: float, top: float, right: float, bottom: float) -> None:
        """Where the page draws the button (logical pixels), so Windows can offer its Snap layouts there."""
        pinning.make_thread_dpi_aware()
        scale = pinning.window_scale(self._hwnd) if self._hwnd else 1.0
        self._frame.set_button(
            (round(left * scale), round(top * scale), round(right * scale), round(bottom * scale))
        )

    def _send_button(self, state: str) -> None:
        """From the window's own thread, where asking the page would wait for itself."""
        script = f"window.__windarMaximizeButton && window.__windarMaximizeButton({json.dumps(state)})"
        threading.Thread(target=self._evaluate, args=(script,), daemon=True).start()

    def _windows_changed(self) -> None:
        """Colors, contrast or regional formats changed in Windows' own Settings."""
        self._set_background(theme.window_background(self._theme))
        self._on_windows_change()

    def _send_maximized(self) -> None:
        self._evaluate(f"window.__windarMaximized && window.__windarMaximized({json.dumps(self._maximized)})")

    def _on_frame_changed(self, *_args: object) -> None:
        """Moved or resized, here or by Windows (Win+arrows, Snap layouts)."""
        if self._hwnd and not win32gui.IsIconic(self._hwnd):
            maximized = winapi.is_zoomed(self._hwnd)
            with self._lock:
                changed = maximized != self._maximized
                self._maximized = maximized
            if changed:
                self._send_maximized()
        self._save_soon()

    def pick_files(self) -> list[Path]:
        chosen = self.window.create_file_dialog(webview.FileDialog.OPEN, allow_multiple=True)
        return [Path(p) for p in chosen or []]

    def pick_client_file(self) -> Path | None:
        chosen = self.window.create_file_dialog(
            webview.FileDialog.OPEN, file_types=(f"{tr('OAuth client file')} (*.json)",)
        )
        return Path(chosen[0]) if chosen else None

    def pick_photo(self) -> Path | None:
        chosen = self.window.create_file_dialog(
            # HEIC is listed so that iPhone photos do not seem to be missing: Windar then says what to do.
            webview.FileDialog.OPEN,
            file_types=(f"{tr('Photos')} (*.jpg;*.jpeg;*.png;*.webp;*.heic;*.heif)",),
        )
        return Path(chosen[0]) if chosen else None

    def save_file(self, name: str) -> Path | None:
        """Asks where to save an .ics file."""
        chosen = self.window.create_file_dialog(
            webview.FileDialog.SAVE, save_filename=name, file_types=(f"{tr('Calendar file')} (*.ics)",)
        )
        path = chosen[0] if isinstance(chosen, list | tuple) and chosen else chosen
        return Path(str(path)) if path else None

    # ---- window events ----------------------------------------------------------------------------

    def _before_show(self) -> None:
        """On the window's own thread, once it is made and before it can be seen."""
        form = self.window.native
        hwnd = form.Handle.ToInt32()
        self._frame.attach(hwnd)
        form.browser.webview.CoreWebView2InitializationCompleted += self._allow_drag_regions

    @staticmethod
    def _allow_drag_regions(webview2: Any, args: Any) -> None:  # noqa: ANN401 (.NET)
        """Parts of the page with the CSS `app-region: drag` act as a title bar."""
        if args.IsSuccess:
            webview2.CoreWebView2.Settings.IsNonClientRegionSupportEnabled = True

    def _on_shown(self) -> None:
        pinning.make_thread_dpi_aware()
        hwnd = pinning.find_own_window(TITLE)
        if not hwnd:
            log.error("Main window not found")
            return
        scale = pinning.window_scale(hwnd)
        work = _work_area(win32gui.GetWindowRect(hwnd))
        if self._state.x is not None and self._state.y is not None:
            saved = (self._state.x, self._state.y, self._state.x + 1, self._state.y + 1)
            work = _work_area(saved)
        left, top, right, bottom = initial_rect(self._state, work, scale)
        winapi.set_window_pos(hwnd, 0, left, top, right - left, bottom - top, win32con.SWP_NOZORDER)
        self._set_icon(hwnd)
        self._hwnd = hwnd
        if self._state.maximized:
            self.toggle_maximized()
        log.info("Main window %#x at %s,%s %sx%s", hwnd, left, top, right - left, bottom - top)

    def _set_icon(self, hwnd: int) -> None:
        if not self._icon_path or not self._icon_path.is_file():
            return
        for which, metric in (
            (win32con.ICON_BIG, win32con.SM_CXICON),
            (win32con.ICON_SMALL, win32con.SM_CXSMICON),
        ):
            size = win32api.GetSystemMetrics(metric)
            key = (self._icon_path, size)
            if key not in self._icons:
                try:
                    handle = win32gui.LoadImage(
                        0, str(self._icon_path), win32con.IMAGE_ICON, size, size, win32con.LR_LOADFROMFILE
                    )
                except win32gui.error:
                    log.warning("Could not load the window icon", exc_info=True)
                    return
                self._icons[key] = int(handle)  # type: ignore[call-overload]
            winapi.send_message(hwnd, win32con.WM_SETICON, which, self._icons[key])

    def _on_loaded(self) -> None:
        self._loaded = True
        if self._maximized:  # restored before the page could hear it
            self._send_maximized()
        self._send_pending()

    def _send_pending(self) -> None:
        with self._lock:
            if not self._loaded:
                return
            scripts, self._pending = self._pending, []
        for script in scripts:
            self._evaluate(script)

    def _on_closing(self) -> bool:
        """Alt+F4 or the taskbar's Close: hide instead, unless the app is quitting."""
        if self._quitting:
            return True
        self.window.hide()
        return False

    def _evaluate(self, script: str) -> None:
        if self._loaded:
            try:
                self.window.evaluate_js(script)
            except Exception:
                log.warning("Main window script failed", exc_info=True)

    def _save_soon(self, *_args: object) -> None:
        with self._lock:
            if self._save_timer:
                self._save_timer.cancel()
            self._save_timer = threading.Timer(_SAVE_DELAY_S, self._save_state)
            self._save_timer.daemon = True
            self._save_timer.start()

    def _save_state(self) -> None:
        if not self._hwnd or win32gui.IsIconic(self._hwnd):
            return
        pinning.make_thread_dpi_aware()
        with self._lock:  # also keeps two saves from sharing the temporary file
            maximized = self._maximized
            left, top, right, bottom = _normal_rect(self._hwnd)
            self._state = MainWindowState(
                x=left, y=top, width=right - left, height=bottom - top, maximized=maximized
            )
            try:
                save_window_state(self._state_path, self._state)
            except OSError:
                log.warning("Could not save the main window state", exc_info=True)
