"""User configuration (config.toml) and window state (state.json)."""

import json
import logging
import re
import tomllib
from pathlib import Path
from typing import Annotated, Any, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, ValidationError, model_validator

from .models import MAX_ALERT_MINUTES

log = logging.getLogger(__name__)

Language = Literal["en", "it"]
LanguageChoice = Literal["system", "en", "it"]
WeekStart = Literal["monday", "sunday", "saturday"]
WeekStartChoice = Literal["system", "monday", "sunday", "saturday"]
TimeFormat = Literal["system", "12h", "24h"]
DateFormat = Literal["system", "dmy", "mdy", "ymd"]
Accent = Literal["windar", "windows"]
OpeningView = Literal["day", "three", "workweek", "week", "month", "year", "agenda"]
TopBar = Literal["full", "standard", "narrow"]
Theme = Literal["light", "system", "dark"]

DEFAULT_CONFIG = """\
# Windar configuration. Most of it is also in Windar's menu > Settings. Restart Windar after editing it here.

# Minutes between automatic refreshes.
refresh_minutes = 5

# Google calendars to show, by calendar id (Google Calendar > Settings > Integrate calendar).
# Empty = the calendars that are checked in Google Calendar.
google_calendar_ids = []

# Turn a source off without signing out.
google_enabled = true
todoist_enabled = true

# Notify this many minutes before a timed event when neither the event nor its calendar has a reminder.
# 0 = only when the event starts.
default_alert_minutes = 10

# Colors: "light", "dark" or "system" (the same as Windows).
theme = "system"

# Show the icon of a newly chosen theme on the taskbar too. Windows has to restart the taskbar for it: it
# disappears for a few seconds and open folders close.
refresh_taskbar = false

# The color of buttons and highlights: "windar" or "windows" (the accent color chosen in Windows).
accent = "windar"

# "system" (the language of Windows), "en" or "it".
language = "system"

# First day of the week: "system" (as in Windows), "monday", "sunday" or "saturday".
week_start = "system"

# "system" (as in Windows), "12h" (3:00 PM) or "24h" (15:00).
time_format = "system"

# Short dates: "system" (as in Windows), "dmy" (31/12/2026), "mdy" (12/31/2026) or "ymd" (2026-12-31).
date_format = "system"

# Keyboard shortcuts with other keys than the usual ones, for example { new-event = "Ctrl+Alt+E" }, and the
# ones that are off. Settings lists them all.
shortcuts = {}
shortcuts_off = ["new-task", "open", "today", "search"]

# What the main window shows when Windar starts: "day", "three" (3 days), "workweek" (Monday to Friday),
# "week", "month", "year" or "agenda".
opening_view = "week"

# The number of each week beside the Month view.
week_numbers = true

# A second time zone beside the hours of the day, for example "America/New_York". Empty = none.
second_time_zone = ""

# The main window's top bar: "full", "standard" or "narrow". It gets smaller by itself in a small window.
top_bar = "full"

# Id of the calendar for new events. Empty = the first one that can be changed.
default_calendar = ""

# Starting widget size in logical pixels. Afterwards, drag the widget's bottom-right corner to resize it,
# and use the tray icon's Size menu to zoom it.
width = 492
height = 860
"""


SHORTCUT = r"((Ctrl|Alt|Shift|Win)\+)+([A-Z0-9]|F([1-9]|1[0-9]|2[0-4])|Space)"
"""Keys as text: "Ctrl+Alt+N"."""

GLOBAL_SHORTCUTS = {
    "new-event": "Ctrl+Alt+N",
    "new-task": "Ctrl+Alt+T",
    "open": "Ctrl+Alt+W",
    "today": "Ctrl+Alt+G",
    "search": "Ctrl+Alt+F",
}
"""The commands with keys that work in any program, and their usual keys. The page has the same list, and that
of the shortcuts of its own window ("app-..."), in frontend/src/lib/shortcut.ts."""

SHORTCUTS_OFF = ["new-task", "open", "today", "search"]
"""Until they are turned on: a global shortcut takes its keys away from every other program."""

_WINDOW_SHORTCUT = r"((Ctrl|Alt|Shift|Win)\+)*([A-Z0-9]|F([1-9]|1[0-9]|2[0-4])|Space)"
"""Inside Windar's window a letter alone is enough."""


def _known_shortcut(name: str) -> str:
    if name not in GLOBAL_SHORTCUTS and not re.fullmatch(r"app-[a-z-]{1,30}", name):
        raise ValueError(f"unknown shortcut {name!r}")
    return name


def _usable_keys(shortcuts: dict[str, str]) -> dict[str, str]:
    for name, keys in shortcuts.items():
        if not re.fullmatch(SHORTCUT if name in GLOBAL_SHORTCUTS else _WINDOW_SHORTCUT, keys):
            raise ValueError(f"not a shortcut: {keys!r}")
        if name in GLOBAL_SHORTCUTS and set(keys.split("+")[:-1]) == {"Shift"}:
            raise ValueError("a shortcut for any program needs Ctrl, Alt or Win")
    return shortcuts


ShortcutName = Annotated[str, AfterValidator(_known_shortcut)]
ShortcutKeys = Annotated[dict[ShortcutName, str], AfterValidator(_usable_keys)]
"""Only the shortcuts whose keys were changed."""


def _known_zone(value: str) -> str:
    if value:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError, OSError) as exc:
            raise ValueError(f"unknown time zone {value!r}") from exc
    return value


OptionalZone = Annotated[str, AfterValidator(_known_zone)]
"""An IANA zone, or "" for none."""


class AppConfig(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    refresh_minutes: int = Field(default=5, ge=1, le=120)
    google_calendar_ids: list[str] = Field(default_factory=list)
    google_enabled: bool = True
    todoist_enabled: bool = True
    default_alert_minutes: int = Field(default=10, ge=0, le=MAX_ALERT_MINUTES)
    theme: Theme = "system"
    refresh_taskbar: bool = False
    accent: Accent = "windar"
    language: LanguageChoice = "system"
    week_start: WeekStartChoice = "system"
    time_format: TimeFormat = "system"
    date_format: DateFormat = "system"
    shortcuts: ShortcutKeys = Field(default_factory=dict)
    shortcuts_off: list[ShortcutName] = Field(default_factory=lambda: list(SHORTCUTS_OFF))
    opening_view: OpeningView = "week"
    week_numbers: bool = True
    second_time_zone: OptionalZone = ""
    top_bar: TopBar = "full"
    default_calendar: str = ""
    width: int = Field(default=492, ge=360, le=1200)
    height: int = Field(default=860, ge=400, le=2400)

    @model_validator(mode="before")
    @classmethod
    def _read_old_shortcut(cls, data: Any) -> Any:  # noqa: ANN401 (whatever the file holds)
        """Files from before `shortcuts` have only the keys of a new event, empty when it was off."""
        if not isinstance(data, dict) or "new_event_shortcut" not in data:
            return data
        if "shortcuts" in data or "shortcuts_off" in data:
            return data
        keys = data["new_event_shortcut"]
        if keys:
            return {**data, "shortcuts": {"new-event": keys}}
        return {**data, "shortcuts_off": ["new-event", *SHORTCUTS_OFF]}

    def global_shortcuts(self) -> dict[str, str]:
        """The keys that Windows should watch for, by command."""
        return {
            name: self.shortcuts.get(name, usual)
            for name, usual in GLOBAL_SHORTCUTS.items()
            if name not in self.shortcuts_off
        }


def load_config(path: Path) -> AppConfig:
    """Read config.toml, creating it with defaults on first run. Invalid files fall back to defaults."""
    if not path.exists():
        path.write_text(DEFAULT_CONFIG, encoding="utf-8")
    try:
        return AppConfig.model_validate(tomllib.loads(path.read_text(encoding="utf-8-sig")))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError, ValidationError):
        log.exception("Invalid %s, using defaults", path)
        return AppConfig()


class WindowState(BaseModel):
    """Where the user last left the widget, in physical pixels. Written by the app."""

    x: int | None = None
    y: int | None = None
    width: int | None = None
    """Base size in logical pixels, before zoom; None = config.toml's."""
    height: int | None = None
    zoom: float = Field(default=1.0, ge=0.5, le=2.0)
    edge_hide: bool = True
    """Tucked away past the screen's right edge, sliding in when the mouse gets there."""


class MainWindowState(BaseModel):
    """Where the user last left the main window: physical pixels of its normal (not maximized) frame."""

    x: int | None = None
    y: int | None = None
    width: int | None = Field(default=None, gt=0, lt=20_000)
    height: int | None = Field(default=None, gt=0, lt=20_000)
    maximized: bool = False


def load_window_state(path: Path) -> WindowState:
    return load_state(path, WindowState)


def load_state[S: BaseModel](path: Path, model: type[S]) -> S:
    """A saved window state; the defaults when missing or unreadable."""
    try:
        return model.model_validate_json(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return model()
    except (ValidationError, json.JSONDecodeError, OSError):
        log.warning("Ignoring unreadable window state %s", path)
        return model()


def save_window_state(path: Path, state: BaseModel) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(state.model_dump_json(), encoding="utf-8")
    tmp.replace(path)
