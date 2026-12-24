"""Light or dark: what Windows uses, for what is drawn before or outside the page.

The pages follow Windows by themselves (the CSS `color-scheme`).
"""

import winreg

from ..config import Theme

_PERSONALIZE = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
_LIGHT, _DARK = "#f7f7f8", "#1c1c1c"  # --main in app.css


def windows_is_light() -> bool:
    """The "app mode" chosen in Windows Settings > Personalization > Colors."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _PERSONALIZE) as key:
            return bool(winreg.QueryValueEx(key, "AppsUseLightTheme")[0])
    except OSError:
        return True  # as Windows does without the value


def is_light(theme: Theme) -> bool:
    """What `theme` comes to right now."""
    return windows_is_light() if theme == "system" else theme == "light"


def window_background(theme: Theme) -> str:
    """The color behind the main window's page, seen while it loads or is resized."""
    return _LIGHT if is_light(theme) else _DARK
