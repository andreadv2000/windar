"""The Settings page: every option in one place, wherever it is kept.

Most live in config.toml, which is edited in place so its comments stay; the widget's size and hiding
are in its window state; starting with Windows is in the registry.
"""

import json
import logging
import re
import threading
import tomllib
from collections.abc import Callable
from pathlib import Path
from typing import Any, Protocol

from pydantic import ConfigDict, Field, ValidationError
from pydantic.alias_generators import to_camel

from .config import (
    SHORTCUT,
    Accent,
    AppConfig,
    DateFormat,
    LanguageChoice,
    OpeningView,
    OptionalZone,
    Theme,
    TimeFormat,
    TopBar,
    WeekStartChoice,
)
from .desktop import autostart
from .desktop.region import WindowsInfo, windows_info
from .models import MAX_ALERT_MINUTES, WireModel
from .services.errors import ServiceError

log = logging.getLogger(__name__)

MAX_CALENDAR_ID = 1024


class Settings(WireModel):
    """All the options, as the Settings page shows them."""

    theme: Theme
    refresh_taskbar: bool
    accent: Accent
    language: LanguageChoice
    week_start: WeekStartChoice
    time_format: TimeFormat
    date_format: DateFormat
    new_event_shortcut: str
    opening_view: OpeningView
    week_numbers: bool
    second_time_zone: str
    top_bar: TopBar
    default_calendar: str
    default_alert_minutes: int
    refresh_minutes: int
    zoom: float
    edge_hide: bool
    autostart: bool
    windows: WindowsInfo
    """What "system" stands for. Not a setting of Windar's."""


class SettingsChange(WireModel):
    """The options to change; the ones left out stay."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, frozen=True, extra="forbid")

    theme: Theme = "system"
    refresh_taskbar: bool = False
    accent: Accent = "windar"
    language: LanguageChoice = "system"
    week_start: WeekStartChoice = "system"
    time_format: TimeFormat = "system"
    date_format: DateFormat = "system"
    new_event_shortcut: str = Field(default="", pattern=rf"^({SHORTCUT})?$")
    opening_view: OpeningView = "week"
    week_numbers: bool = True
    second_time_zone: OptionalZone = ""
    top_bar: TopBar = "full"
    default_calendar: str = Field(default="", max_length=MAX_CALENDAR_ID)
    default_alert_minutes: int = Field(default=10, ge=0, le=MAX_ALERT_MINUTES)
    refresh_minutes: int = Field(default=5, ge=1, le=120)
    zoom: float = Field(default=1.0, ge=0.5, le=2.0)
    edge_hide: bool = True
    autostart: bool = False


IN_FILE = {
    "theme",
    "refresh_taskbar",
    "accent",
    "language",
    "week_start",
    "time_format",
    "date_format",
    "new_event_shortcut",
    "opening_view",
    "week_numbers",
    "second_time_zone",
    "top_bar",
    "default_calendar",
    "default_alert_minutes",
    "refresh_minutes",
}


class Widget(Protocol):
    """What the settings need of the widget's window."""

    @property
    def zoom(self) -> float: ...
    @property
    def edge_hide(self) -> bool: ...
    def set_zoom(self, zoom: float) -> None: ...
    def set_edge_hide(self, enabled: bool) -> None: ...


def write_config(path: Path, values: dict[str, Any]) -> None:
    """Set top-level keys of a TOML file, leaving everything else in it as it is."""
    try:
        text = path.read_text(encoding="utf-8-sig")
        before = tomllib.loads(text)
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
        raise ServiceError(f"config.toml has a mistake, so nothing was saved: {exc}") from exc
    for key, value in values.items():
        line = f"{key} = {json.dumps(value, ensure_ascii=False)}\n"  # the same as TOML for these types
        pattern = re.compile(rf"^[ \t]*{re.escape(key)}[ \t]*=.*\n?", re.MULTILINE)
        found = pattern.search(text)
        start, end = found.span() if found else (len(text), len(text))
        gap = "" if found else "\n"  # a new key goes after an empty line
        text = text[:start] + gap + line + text[end:]
    try:
        saved = tomllib.loads(text) == {**before, **values}
    except tomllib.TOMLDecodeError:
        saved = False
    if not saved:  # an unusual file, for example with tables
        raise ServiceError(f"config.toml could not be changed safely: set {', '.join(values)} in it by hand")
    tmp = path.with_suffix(".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


class SettingsService:
    def __init__(
        self,
        path: Path,
        config: AppConfig,
        *,
        widget: Callable[[], Widget | None] = lambda: None,
        on_config: Callable[[AppConfig], None] = lambda _config: None,
        on_change: Callable[[dict[str, Any]], None] = lambda _settings: None,
        on_theme: Callable[[dict[str, Any]], None] = lambda _settings: None,
        use_shortcut: Callable[[str], bool] = lambda _keys: True,
    ) -> None:
        """`widget`: its window, None until it is made. `on_config`: uses the new config.toml values.
        `on_change`: tells every window. `on_theme`: before it, when the user (not Windows) chose a theme.
        `use_shortcut`: False when another program has the keys."""
        self._use_shortcut = use_shortcut
        self._path = path
        self._config = config
        self._widget = widget
        self._on_config = on_config
        self._on_change = on_change
        self._on_theme = on_theme
        self._lock = threading.Lock()

    def current(self) -> dict[str, Any]:
        """As sent to the UI."""
        widget = self._widget()
        return Settings(
            **{key: getattr(self._config, key) for key in IN_FILE},
            zoom=widget.zoom if widget else 1.0,
            edge_hide=widget.edge_hide if widget else True,
            autostart=autostart.is_enabled(),
            windows=windows_info(),
        ).model_dump(by_alias=True)

    def change(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Save and apply the options in `payload` (camelCase). Returns all of them."""
        try:
            wanted = SettingsChange.model_validate(payload)
        except ValidationError as exc:
            log.warning("Rejected settings from UI: %s", exc)
            raise ValueError("This setting is not valid") from exc
        values = wanted.model_dump(include=wanted.model_fields_set)
        with self._lock:
            self._apply(values)
            settings = self.current()
            try:
                if "theme" in values:
                    self._on_theme(settings)
                self._on_change(settings)
            except Exception:  # it is saved, whatever a window answers
                log.exception("Could not tell the windows about the new settings")
        return settings

    def announce(self) -> None:
        """Tell every window again: something changed in Windows' own Settings."""
        with self._lock:
            self._on_config(self._config)
            self._on_change(self.current())

    def _apply(self, values: dict[str, Any]) -> None:
        shortcut = values.get("new_event_shortcut")
        if shortcut is not None and not self._use_shortcut(shortcut):
            self._use_shortcut(self._config.new_event_shortcut)
            raise ServiceError(f"{shortcut} is already used by another program")
        in_file = {key: value for key, value in values.items() if key in IN_FILE}
        if in_file:
            write_config(self._path, in_file)
            # Only what was asked for: other edits of the file still wait for a restart.
            self._config = self._config.model_copy(update=in_file)
            self._on_config(self._config)
        widget = self._widget()
        if widget and "zoom" in values:
            widget.set_zoom(values["zoom"])
        if widget and "edge_hide" in values:
            widget.set_edge_hide(values["edge_hide"])
        if "autostart" in values:
            autostart.set_enabled(values["autostart"])
