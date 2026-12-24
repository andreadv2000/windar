"""Per-user folders: config (roaming), data and logs (local). Nothing is written inside the repo."""

from pathlib import Path

from platformdirs import user_config_path, user_data_path, user_log_path

APP_NAME = "WinCalendarWidget"


def _ensure(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def config_dir() -> Path:
    """%APPDATA%\\WinCalendarWidget: config.toml and client_secret.json."""
    return _ensure(user_config_path(APP_NAME, appauthor=False, roaming=True))


def data_dir() -> Path:
    """%LOCALAPPDATA%\\WinCalendarWidget: cache and window state."""
    return _ensure(user_data_path(APP_NAME, appauthor=False))


def log_dir() -> Path:
    return _ensure(user_log_path(APP_NAME, appauthor=False))
