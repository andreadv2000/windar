"""Entry point: wires config, services, bridge and the desktop window together."""

import argparse
import ctypes
import getpass
import json
import logging
import os
import sys
import threading
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import webview
import win32api
import win32con
import win32gui
from PIL.Image import Image

from . import i18n, logs, paths, ui
from .bridge import Api, Rect
from .cache import Cache
from .config import AppConfig, WindowState, load_config, load_window_state, save_window_state
from .desktop import (
    autostart,
    commands,
    edge,
    icon,
    jumplist,
    pinning,
    shape,
    shortcuts,
    sizing,
    taskbar,
    theme,
    toasts,
    winapi,
)
from .desktop.hotkey import Hotkeys
from .desktop.instance import SingleInstance
from .desktop.mainwindow import MainWindow
from .desktop.popups import PopupHandle, Popups
from .desktop.region import windows_info
from .desktop.toasts import Toaster
from .desktop.tray import Tray
from .notifications import NotificationService, SentLog
from .services.app_keys import load_app_keys
from .services.errors import ServiceError
from .services.google_auth import GoogleAuth
from .services.ics import IcsService
from .services.photo import PhotoReader
from .services.places import PlaceSearch
from .services.secrets import KeyringStore, SecretStore
from .services.todoist import TodoistClient
from .services.weather import WeatherService
from .settings import SettingsService
from .store import DurationStore, TemplateStore
from .sync import SyncService
from .visibility import Visibility

log = logging.getLogger("wincal")

WINDOW_TITLE = "Windar Widget"
APP_ID = "Windar.CalendarWidget"
SCREEN_MARGIN = 24
_SAVE_DELAY_S = 0.6


def _base_size(config: AppConfig, state: WindowState) -> tuple[int, int]:
    return sizing.clamp_base(state.width or config.width, state.height or config.height)


def _work_area(point: tuple[int, int]) -> tuple[int, int, int, int]:
    monitor = win32api.MonitorFromPoint(point, win32con.MONITOR_DEFAULTTONEAREST)
    left, top, right, bottom = win32api.GetMonitorInfo(monitor)["Work"]
    return left, top, right, bottom


def _geometry(hwnd: int, config: AppConfig, state: WindowState) -> tuple[int, int, int, int]:
    """Position and size in physical pixels. The page renders at the display scale, so the window must be
    base size x zoom x scale for the layout to get its intended CSS width. Height is capped to the screen."""
    scale = pinning.window_scale(hwnd)
    width, height = sizing.window_size(_base_size(config, state), state.zoom, scale)
    margin = round(SCREEN_MARGIN * scale)
    point = (state.x, state.y) if state.x is not None and state.y is not None else (0, 0)
    left, top, right, bottom = _work_area(point)
    height = min(height, bottom - top - 2 * margin)
    if state.x is not None and state.y is not None:
        # Keep it on screen if the monitor setup changed since it was saved.
        x = min(max(state.x, left), right - width)
        y = min(max(state.y, top), bottom - height)
        return x, y, width, height
    return right - width - margin, top + margin, width, height


class DesktopWindow:
    """Owns the pywebview window and its Windows-specific behaviour."""

    def __init__(
        self,
        config: AppConfig,
        api: Api,
        state_path: Path,
        dev: bool,
        *,
        keep_open: Callable[[], bool] = lambda: False,
        settings: dict[str, Any] | None = None,
    ) -> None:
        """`keep_open`: while True the widget stays slid out from the screen edge (a popup of it is open)."""
        self._state_path = state_path
        self._keep_open = keep_open
        self._drawer: edge.EdgeDrawer | None = None
        self._hwnd = 0
        self._shape = shape.WindowShape()
        self._save_timer: threading.Timer | None = None
        self._keep_down: pinning.KeepDown | None = None
        self._config = config
        self._state = load_window_state(state_path)
        self._size_lock = threading.Lock()
        window = webview.create_window(
            WINDOW_TITLE,
            url=ui.dev_url() if dev else None,
            html=None if dev else ui.ui_html(settings=settings),
            js_api=api,
            width=config.width,  # replaced by the DPI-scaled size once shown
            height=config.height,
            resizable=False,
            frameless=True,
            easy_drag=False,  # only the `pywebview-drag-region` element moves the window
            transparent=True,  # see-through once shape.make_transparent runs
        )
        if window is None:
            raise RuntimeError("pywebview could not create the window")
        self.window = window
        self.window.events.shown += self._on_shown
        self.window.events.moved += self._on_moved
        self.window.events.loaded += self._send_zoom

    @property
    def zoom(self) -> float:
        return self._state.zoom

    @property
    def edge_hide(self) -> bool:
        return self._state.edge_hide

    def set_edge_hide(self, enabled: bool) -> None:
        """From the tray menu: tuck the widget past the screen edge, or keep it on the desktop."""
        with self._size_lock:
            self._state = self._state.model_copy(update={"edge_hide": enabled})
        if self._hwnd:
            if enabled and self._drawer is None:
                self._start_drawer()
            elif not enabled and self._drawer is not None:
                drawer, self._drawer = self._drawer, None
                drawer.stop()
        self._save_soon()

    def _start_drawer(self) -> None:
        self._drawer = edge.EdgeDrawer(self._hwnd, SCREEN_MARGIN, self._keep_open)
        self._drawer.start()

    def resize(self, width: float, height: float) -> None:
        """From the corner grip: the new window size in logical pixels (zoom included)."""
        pinning.make_thread_dpi_aware()
        with self._size_lock:
            base = sizing.base_from_window(width, height, self._state.zoom)
            self._state = self._state.model_copy(update={"width": base[0], "height": base[1]})
            self._apply_size()
        self._save_soon()

    def set_zoom(self, zoom: float) -> None:
        """From the tray menu: scale the whole widget, text included."""
        pinning.make_thread_dpi_aware()
        with self._size_lock:
            self._state = self._state.model_copy(update={"zoom": sizing.nearest_zoom(zoom)})
            self._apply_size()
        self._send_zoom()
        self._save_soon()

    def _apply_size(self) -> None:
        """Resize the window, keeping its top-left corner and its bottom on the screen."""
        if not self._hwnd:
            return
        scale = pinning.window_scale(self._hwnd)
        width, height = sizing.window_size(_base_size(self._config, self._state), self._state.zoom, scale)
        x, y, _, _ = win32gui.GetWindowRect(self._hwnd)
        if self._drawer:  # x is off screen when tucked away: measure from where it slides out to
            x = self._drawer.shown_x()
        left, top, right, bottom = _work_area((max(x, 0), y))
        height = min(height, bottom - max(y, top))
        width = min(width, right - max(x, left)) if not self._drawer else min(width, right - left)
        flags = win32con.SWP_NOZORDER | win32con.SWP_NOACTIVATE | win32con.SWP_NOMOVE
        winapi.set_window_pos(self._hwnd, 0, 0, 0, width, height, flags)
        if self._drawer:
            self._drawer.place()

    def _send_zoom(self) -> None:
        self.window.evaluate_js(f"window.__wincalZoom && window.__wincalZoom({self._state.zoom})")

    def set_shape(self, rects: list[Rect]) -> None:
        pinning.make_thread_dpi_aware()  # rects are physical pixels
        self._shape.set(rects)

    def pick_files(self) -> list[Path]:
        chosen = self.window.create_file_dialog(webview.FileDialog.OPEN, allow_multiple=True)
        return [Path(p) for p in chosen or []]

    def pick_client_file(self) -> Path | None:
        chosen = self.window.create_file_dialog(
            webview.FileDialog.OPEN, file_types=(f"{i18n.tr('OAuth client file')} (*.json)",)
        )
        return Path(chosen[0]) if chosen else None

    @property
    def hwnd(self) -> int:
        return self._hwnd

    def notify_changed(self, day: str | None) -> None:
        """Something was created or connected in the main window: reload, and show `day` if given."""
        self.window.evaluate_js(f"window.__wincalChanged && window.__wincalChanged({json.dumps(day)})")

    def send_settings(self, settings: dict[str, Any]) -> None:
        self.window.evaluate_js(f"window.__windarSettings && window.__windarSettings({json.dumps(settings)})")

    def refresh(self) -> None:
        self.window.evaluate_js("window.__wincalRefresh && window.__wincalRefresh()")

    def close(self) -> None:
        if self._keep_down:
            self._keep_down.stop()
        if self._drawer:
            self._drawer.stop()
        self.window.destroy()

    def _on_shown(self) -> None:
        # Found through Win32, not window.native.Handle: that .NET call hangs from this worker thread.
        pinning.make_thread_dpi_aware()
        hwnd = pinning.find_own_window(WINDOW_TITLE)
        if not hwnd:
            log.error("Widget window not found: cannot pin it to the desktop")
            return
        x, y, width, height = _geometry(hwnd, self._config, self._state)
        log.info("Window geometry %s,%s %sx%s (scale %.2f)", x, y, width, height, pinning.window_scale(hwnd))
        winapi.set_window_pos(hwnd, 0, x, y, width, height, win32con.SWP_NOZORDER | win32con.SWP_NOACTIVATE)
        transparent = shape.make_transparent(hwnd)
        log.info("Window transparency: %s", transparent)
        pinned = pinning.pin_to_desktop(hwnd)
        log.info("Window %#x pinned (desktop owner: %s)", hwnd, pinned)
        self._keep_down = pinning.KeepDown(
            hwnd, refresh=shape.make_transparent, paused=lambda: bool(self._drawer and self._drawer.revealed)
        )
        self._keep_down.start()
        self._hwnd = hwnd
        self._shape.attach(hwnd)
        if self._state.edge_hide:
            self._start_drawer()
            log.info("Widget tucked away at the screen's right edge")

    def _on_moved(self) -> None:
        self._save_soon()

    def _save_soon(self) -> None:
        # Moves and resizes come continuously while dragging: save once the window rests.
        if self._save_timer:
            self._save_timer.cancel()
        self._save_timer = threading.Timer(_SAVE_DELAY_S, self._save_state)
        self._save_timer.daemon = True
        self._save_timer.start()

    def _save_state(self) -> None:
        pinning.make_thread_dpi_aware()
        if self._hwnd:
            left, top, _, _ = win32gui.GetWindowRect(self._hwnd)
            if self._drawer:  # save where it slides out to, not where it hides
                left = self._drawer.shown_x()
            with self._size_lock:
                self._state = self._state.model_copy(update={"x": left, "y": top})
                save_window_state(self._state_path, self._state)


def _hour24(config: AppConfig) -> bool:
    return windows_info().hour24 if config.time_format == "system" else config.time_format == "24h"


def _start_notifications(
    sync: SyncService,
    icon_path: Path,
    main_window: MainWindow,
    refresh: Callable[[], None],
    config: AppConfig,
) -> NotificationService | None:
    """Windows notifications for reminders, events starting and tasks due. None if Windows refuses."""

    def complete(task_id: str) -> None:
        sync.set_task_completed(task_id, True)
        refresh()

    try:
        toaster = Toaster(icon_path, on_open=main_window.show_day, on_complete=complete)
    except Exception:
        log.exception("Notifications unavailable")
        return None
    service = NotificationService(
        snapshot=sync.cached_snapshot,
        projects=lambda: {p.id: p.name for p in sync.projects()},
        show=toaster.show,
        sent=SentLog(paths.data_dir() / "notified.json"),
        default_alert=config.default_alert_minutes,
        hour24=_hour24(config),
    )
    service.start()
    return service


def _connect_google_cli(auth: GoogleAuth) -> int:
    if not auth.can_sign_in():
        print(f"Put the Google OAuth client file (Desktop app) at:\n  {auth.client_secret_path}")
        return 1
    auth.authorize()
    print("Google Calendar connected.")
    return 0


def _connect_todoist_cli(sync: SyncService) -> int:
    token = getpass.getpass("Todoist API token (Settings > Integrations > Developer): ")
    sync.connect_todoist(token)
    print("Todoist connected.")
    return 0


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="wincal", description="Windar, a desktop calendar widget")
    parser.add_argument("--dev", action="store_true", help="load the UI from the Vite dev server")
    parser.add_argument("--debug", action="store_true", help="verbose logs")
    parser.add_argument(
        "--devtools", action="store_true", help="WebView developer tools (shows a size label while resizing)"
    )
    parser.add_argument("--connect-google", action="store_true", help="sign in to Google and exit")
    parser.add_argument("--connect-todoist", action="store_true", help="store a Todoist API token and exit")
    parser.add_argument(
        "--background", action="store_true", help="start with the widget only (used at Windows sign-in)"
    )
    commands.add_arguments(parser)
    # Windows adds -Embedding when a notification click starts Windar.
    args, unknown = parser.parse_known_args(argv)
    args.background = args.background or "-Embedding" in unknown
    return args


def _set_app_id() -> None:
    """Group Windar's windows on the taskbar under its own name and icon, not Python's."""
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    except (AttributeError, OSError):
        log.debug("Could not set the app id", exc_info=True)


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(argv)

    logs.setup(paths.log_dir(), debug=args.debug)
    pinning.make_process_dpi_aware()
    config = load_config(paths.config_dir() / "config.toml")
    secrets = KeyringStore()
    app_keys = load_app_keys()
    google_auth = GoogleAuth(paths.config_dir() / "client_secret.json", secrets, windar_key=app_keys.google)
    cache = Cache(paths.data_dir() / "cache.sqlite3")
    ics = IcsService(paths.config_dir() / "calendar_links.json", secrets)
    visibility = Visibility(paths.config_dir() / "visibility.json")
    durations = DurationStore(paths.data_dir() / "durations.json")
    sync = SyncService(
        config,
        cache,
        secrets,
        google_auth,
        todoist_factory=lambda token: TodoistClient(token, durations=durations),
        ics=ics,
        visibility=visibility,
        accounts_file=paths.config_dir() / "accounts.json",
        app_keys=app_keys,
    )

    if args.connect_google or args.connect_todoist:
        try:
            return _connect_google_cli(google_auth) if args.connect_google else _connect_todoist_cli(sync)
        except ServiceError as exc:
            print(f"Failed: {exc}")
            return 1
        finally:
            sync.close()
            cache.close()

    instance = SingleInstance(commands.Mailbox(paths.data_dir() / "commands"))
    if not instance.primary:
        log.info("Windar already running")
        if not args.background:
            instance.ask(commands.from_arguments(args))
        sync.close()
        cache.close()
        return 0
    try:
        _run(args, instance, config, sync=sync, google_auth=google_auth, ics=ics, secrets=secrets)
    finally:
        sync.close()
        cache.close()
    return 0


def _make_settings(config: AppConfig, sync: SyncService, holder: dict[str, Any]) -> SettingsService:
    """`holder`: the windows and the notifier, which are made later."""

    def use_config(new: AppConfig) -> None:
        sync.use_config(new)
        if i18n.set_language(new):
            if holder.get("tray"):
                holder["tray"].update()
            _write_jump_list(holder["icon"])
        if holder.get("notifier"):
            holder["notifier"].configure(default_alert=new.default_alert_minutes, hour24=_hour24(new))

    def settings_changed(values: dict[str, Any]) -> None:
        _use_icon(theme.is_light(values["theme"]), holder)
        for key in ("window", "main", "popups"):
            if key in holder:
                holder[key].send_settings(values)

    def theme_chosen(values: dict[str, Any]) -> None:
        changed = _use_icon(theme.is_light(values["theme"]), holder)
        if changed and values["refreshTaskbar"] and getattr(sys, "frozen", False):
            taskbar.restart_soon()

    return SettingsService(
        paths.config_dir() / "config.toml",
        config,
        widget=lambda: holder.get("window"),
        on_config=use_config,
        on_change=settings_changed,
        on_theme=theme_chosen,
        use_shortcuts=lambda keys: holder["hotkeys"].set(keys) if holder.get("hotkeys") else [],
    )


def _use_icon(light: bool, holder: dict[str, Any]) -> bool:
    """The icon for the theme, everywhere Windows shows it. False, doing nothing, when it is there already."""
    path = icon.icon_path(light)
    if holder.get("icon") == path:
        return False
    holder["icon"] = path
    if "main" in holder:
        holder["main"].set_icon(path)
    if "tray" in holder:
        holder["tray"].set_icon(icon.icon_image(light))
    if holder.get("notifier"):
        toasts.set_icon(path)
    _write_jump_list(path)
    if getattr(sys, "frozen", False):
        shortcuts.set_icon(sys.executable, path)
    return True


def _write_jump_list(icon_path: Path) -> None:
    """Only the installed Windar: its shortcuts start Windar.exe."""
    if getattr(sys, "frozen", False):
        jumplist.update(APP_ID, sys.executable, icon_path)


def _make_main_window(
    make_api: Callable[..., Api],
    holder: dict[str, Any],
    args: argparse.Namespace,
    settings: SettingsService,
) -> MainWindow:
    api = make_api(
        pick_files=lambda: holder["main"].pick_files(),  # noqa: PLW0108 (window made later)
        pick_client_file=lambda: holder["main"].pick_client_file(),  # noqa: PLW0108
        pick_photo=lambda: holder["main"].pick_photo(),  # noqa: PLW0108
        save_file=lambda name: holder["main"].save_file(name),  # noqa: PLW0108
        window_control=lambda action: holder["main"].control(action),  # noqa: PLW0108
        opened_file=lambda: holder.get("file"),
        place_maximize_button=lambda *box: holder["main"].set_maximize_button(*box),  # noqa: PLW0108
    )
    window = holder["main"] = MainWindow(
        api,
        paths.data_dir() / "main_window.json",
        holder["icon"],
        args.dev,
        settings=settings.current(),
        on_windows_change=settings.announce,
    )
    return window


def _make_tray(
    image: Image,
    desktop: DesktopWindow,
    main_window: MainWindow,
    settings: SettingsService,
    *,
    refresh: Callable[[], None],
    quit_app: Callable[[], None],
) -> Tray:
    def change_setting(name: str, value: object) -> None:
        """The Settings page shows it too."""
        settings.change({name: value})

    return Tray(
        image,
        on_open=main_window.show,
        on_new_event=lambda: main_window.run("new-event"),
        on_refresh=refresh,
        on_quit=quit_app,
        on_zoom=lambda zoom: change_setting("zoom", zoom),
        zoom=lambda: desktop.zoom,
        on_edge_hide=lambda enabled: change_setting("edgeHide", enabled),
        on_autostart=lambda enabled: change_setting("autostart", enabled),
        edge_hide=lambda: desktop.edge_hide,
        config_dir=paths.config_dir(),
        log_dir=paths.log_dir(),
    )


def _use_shortcuts(hotkeys: Hotkeys, shortcuts: dict[str, str], tray: Tray) -> None:
    """At start-up: say so when another program has the keys, or they would just not work."""
    taken = hotkeys.set(shortcuts)
    if taken:
        keys = ", ".join(shortcuts[name] for name in taken)
        log.warning("Shortcuts taken: %s", keys)
        message = "{keys} is already used by another program. Choose other keys in Windar's Settings."
        tray.notify("Windar", i18n.tr(message, keys=keys))


def _run_command(command: commands.Command, holder: dict[str, Any]) -> None:
    """From the jump list, a global shortcut, an opened file or a second start: the main window does it."""
    if command.action == "import" and command.path:
        holder["file"] = Path(command.path)
    if command.action == "open":
        holder["main"].show()
    else:
        holder["main"].run(command.action)


def _open_folder(name: str) -> None:
    os.startfile(paths.log_dir() if name == "logs" else paths.config_dir())  # noqa: S606


def _run(
    args: argparse.Namespace,
    instance: SingleInstance,
    config: AppConfig,
    *,
    sync: SyncService,
    google_auth: GoogleAuth,
    ics: IcsService,
    secrets: SecretStore,
) -> None:
    """Make the windows, tray and notifications, and run until Quit."""
    _set_app_id()
    i18n.set_language(config)
    if autostart.is_enabled():
        autostart.set_enabled(True)  # keep the sign-in command current (path, --background)

    holder: dict[str, Any] = {}  # windows are made after their bridges
    light = theme.is_light(config.theme)
    _use_icon(light, holder)
    places = PlaceSearch()
    photos = PhotoReader(secrets)
    weather = WeatherService(paths.config_dir() / "weather.json", paths.data_dir() / "forecast.json")
    templates = TemplateStore(paths.config_dir() / "templates.json")

    def changed(day: str | None) -> None:
        """Something was created, toggled or connected: every window reloads."""
        for key in ("window", "main"):
            if key in holder:
                holder[key].notify_changed(day)

    settings = _make_settings(config, sync, holder)

    def make_api(**window: Any) -> Api:  # noqa: ANN401 (keyword arguments of Api)
        return Api(
            sync,
            google_auth,
            places=places,
            photos=photos,
            weather=weather,
            ics=ics,
            settings=settings,
            templates=templates,
            open_folder=_open_folder,
            open_popup=popups.open,
            open_main=lambda day: holder["main"].show_day(day) if day else holder["main"].show(),
            open_form=lambda action, detail: holder["main"].run(action, detail),  # noqa: PLW0108 (window made later)
            on_change=changed,
            **window,
        )

    def popup_api(handle: PopupHandle) -> Api:
        return make_api(
            set_shape=handle.set_shape,
            close_window=lambda: popups.close(handle),
            grow_window=lambda height: popups.grow(handle, height),
        )

    popups = holder["popups"] = Popups(
        popup_api, anchor=lambda: holder["window"].hwnd, dev=args.dev, settings=settings.current
    )
    api = make_api(
        set_shape=lambda rects: holder["window"].set_shape(rects),  # noqa: PLW0108 (window made later)
        pick_files=lambda: holder["window"].pick_files(),  # noqa: PLW0108
        pick_client_file=lambda: holder["window"].pick_client_file(),  # noqa: PLW0108
        resize=lambda width, height: holder["window"].resize(width, height),  # noqa: PLW0108
    )
    desktop = holder["window"] = DesktopWindow(
        config,
        api,
        paths.data_dir() / "state.json",
        args.dev,
        keep_open=popups.is_open,
        settings=settings.current(),
    )
    main_window = _make_main_window(make_api, holder, args, settings)

    def refresh_all() -> None:
        desktop.refresh()
        main_window.refresh()

    notifier = holder["notifier"] = _start_notifications(
        sync, holder["icon"], main_window, refresh_all, config
    )
    instance.listen(lambda command: _run_command(command, holder))

    def quit_app() -> None:
        if notifier:
            notifier.stop()
        popups.close_all()
        main_window.quit()
        desktop.close()

    tray = holder["tray"] = _make_tray(
        icon.icon_image(light), desktop, main_window, settings, refresh=refresh_all, quit_app=quit_app
    )
    tray.start()
    hotkeys = holder["hotkeys"] = Hotkeys(lambda name: _run_command(commands.named(name), holder))

    def opened() -> None:
        """Once the windows are there."""
        _use_shortcuts(hotkeys, config.global_shortcuts(), tray)
        if not args.background:
            _run_command(commands.from_arguments(args), holder)

    log.info("Starting Windar (dev=%s, background=%s)", args.dev, args.background)
    try:
        webview.start(opened, debug=args.devtools)
    finally:
        tray.stop()
        places.close_connection()
        weather.close_connection()


if __name__ == "__main__":
    sys.exit(main())
