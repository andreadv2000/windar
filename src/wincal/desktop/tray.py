"""Notification-area icon: refresh, connect accounts, autostart, open folders, quit."""

import logging
import os
from collections.abc import Callable
from pathlib import Path

import pystray
from PIL import Image

from ..i18n import tr
from . import autostart
from .sizing import ZOOMS

log = logging.getLogger(__name__)


class Tray:
    def __init__(
        self,
        image: Image.Image,
        *,
        on_open: Callable[[], None],
        on_new_event: Callable[[], None],
        on_refresh: Callable[[], None],
        on_quit: Callable[[], None],
        on_zoom: Callable[[float], None],
        zoom: Callable[[], float],
        on_edge_hide: Callable[[bool], None],
        edge_hide: Callable[[], bool],
        on_autostart: Callable[[bool], None],
        config_dir: Path,
        log_dir: Path,
    ) -> None:
        def text(english: str) -> Callable[[object], str]:
            return lambda _item: tr(english)  # asked each time: the language can change

        def item(english: str, action: Callable[[], None]) -> pystray.MenuItem:
            return pystray.MenuItem(text(english), lambda _icon, _item: _safe(action))

        def zoom_item(value: float) -> pystray.MenuItem:
            return pystray.MenuItem(
                f"{round(value * 100)}%",
                lambda _icon, _item: _safe(lambda: on_zoom(value)),
                checked=lambda _item: abs(zoom() - value) < 0.01,  # noqa: PLR2004
                radio=True,
            )

        menu = pystray.Menu(
            pystray.MenuItem(text("Open Windar"), lambda _icon, _item: _safe(on_open), default=True),
            item("New event", on_new_event),
            pystray.Menu.SEPARATOR,
            item("Refresh", on_refresh),
            pystray.MenuItem(text("Widget size"), pystray.Menu(*(zoom_item(z) for z in ZOOMS))),
            pystray.MenuItem(
                text("Hide widget at screen edge"),
                lambda _icon, _item: _safe(lambda: on_edge_hide(not edge_hide())),
                checked=lambda _item: edge_hide(),
            ),
            pystray.MenuItem(
                text("Start with Windows"),
                lambda _icon, _item: _safe(lambda: on_autostart(not autostart.is_enabled())),
                checked=lambda _item: autostart.is_enabled(),
            ),
            pystray.Menu.SEPARATOR,
            item("Open config folder", lambda: os.startfile(config_dir)),  # noqa: S606
            item("Open logs", lambda: os.startfile(log_dir)),  # noqa: S606
            pystray.Menu.SEPARATOR,
            item("Quit", on_quit),
        )
        self._icon = pystray.Icon("wincal", image, "Windar", menu)

    def start(self) -> None:
        self._icon.run_detached()

    def stop(self) -> None:
        self._icon.stop()

    def update(self) -> None:
        """Write the menu again, after a change of language."""
        self._icon.update_menu()

    def set_icon(self, image: Image.Image) -> None:
        """After a change of theme; failures are only logged."""
        try:
            self._icon.icon = image
        except Exception:
            log.exception("Could not change the tray icon")

    def notify(self, title: str, message: str) -> None:
        """A Windows notification from the tray icon; failures are only logged."""
        try:
            self._icon.notify(message, title)
        except Exception:
            log.exception("Tray notification failed")


def _safe(action: Callable[[], None]) -> None:
    try:
        action()
    except Exception:
        log.exception("Tray action failed")
