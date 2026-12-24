"""What Windows' own Settings say: language, date and time formats, accent color."""

import ctypes
import winreg

from ..config import Language, WeekStart
from ..models import WireModel

_LOCALE_SSHORTDATE = 0x1F
_LOCALE_STIMEFORMAT = 0x1003
_LOCALE_IFIRSTDAYOFWEEK = 0x100C
_LANG_ITALIAN = 0x10
_PRIMARY_LANGUAGE = 0x3FF
_FIRST_DAYS: dict[str, WeekStart] = {"0": "monday", "5": "saturday", "6": "sunday"}
_ACCENT_KEY = r"Software\Microsoft\Windows\CurrentVersion\Explorer\Accent"
_LIGHTER, _DARKER = 1, 4
"""Places in AccentPalette, from the lightest to the darkest shade; 3 is the color itself."""


class WindowsInfo(WireModel):
    language: Language
    """What "system" stands for among Windar's own languages."""
    short_date: str
    """The short date, in Windows' notation: "dd/MM/yyyy"."""
    hour24: bool
    week_start: WeekStart
    accent_light: str | None
    """The accent color to use on light backgrounds, as "#rrggbb"."""
    accent_dark: str | None


def _locale_info(kind: int) -> str:
    text = ctypes.create_unicode_buffer(80)
    length = ctypes.windll.kernel32.GetLocaleInfoEx(None, kind, text, len(text))
    return text.value if length else ""


def ui_language() -> Language:
    language = ctypes.windll.kernel32.GetUserDefaultUILanguage()
    return "it" if language & _PRIMARY_LANGUAGE == _LANG_ITALIAN else "en"


def accent_shades(palette: bytes) -> tuple[str, str] | None:
    """The shades Windows uses on light and on dark backgrounds."""
    colors = [palette[i : i + 3].hex() for i in range(0, len(palette) - 3, 4)]
    return (f"#{colors[_DARKER]}", f"#{colors[_LIGHTER]}") if len(colors) > _DARKER else None


def _accent() -> tuple[str, str] | None:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _ACCENT_KEY) as key:
            value = winreg.QueryValueEx(key, "AccentPalette")[0]
    except OSError:
        return None
    return accent_shades(value) if isinstance(value, bytes) else None


def windows_info() -> WindowsInfo:
    accent = _accent()
    return WindowsInfo(
        language=ui_language(),
        short_date=_locale_info(_LOCALE_SSHORTDATE) or "M/d/yyyy",
        hour24="H" in _locale_info(_LOCALE_STIMEFORMAT),
        week_start=_FIRST_DAYS.get(_locale_info(_LOCALE_IFIRSTDAYOFWEEK), "monday"),
        accent_light=accent[0] if accent else None,
        accent_dark=accent[1] if accent else None,
    )
