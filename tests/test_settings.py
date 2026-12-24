import tomllib
from pathlib import Path
from typing import Any

import pytest

from test_sync import Env
from wincal.bridge import Api
from wincal.config import DEFAULT_CONFIG, AppConfig, load_config
from wincal.desktop import autostart, theme
from wincal.services.errors import ServiceError
from wincal.settings import SettingsService, write_config
from wincal.ui import ui_html


class FakeWidget:
    zoom = 1.0
    edge_hide = True

    def set_zoom(self, zoom: float) -> None:
        self.zoom = zoom

    def set_edge_hide(self, enabled: bool) -> None:
        self.edge_hide = enabled


@pytest.fixture(autouse=True)
def run_key(monkeypatch: pytest.MonkeyPatch) -> dict[str, bool]:
    """Stands in for the registry."""
    state = {"on": False}
    monkeypatch.setattr(autostart, "is_enabled", lambda: state["on"])
    monkeypatch.setattr(autostart, "set_enabled", lambda on: state.update(on=on))
    return state


class Setup:
    def __init__(self, folder: Path) -> None:
        self.path = folder / "config.toml"
        self.widget = FakeWidget()
        self.configs: list[AppConfig] = []
        self.sent: list[dict[str, Any]] = []
        self.service = SettingsService(
            self.path,
            load_config(self.path),
            widget=lambda: self.widget,
            on_config=self.configs.append,
            on_change=self.sent.append,
        )


@pytest.fixture
def setup(tmp_path: Path) -> Setup:
    return Setup(tmp_path)


def test_new_config_file_holds_the_defaults(setup: Setup) -> None:
    assert load_config(setup.path) == AppConfig()
    assert set(tomllib.loads(DEFAULT_CONFIG)) == set(AppConfig.model_fields)


def test_change_is_saved_applied_and_sent(setup: Setup) -> None:
    result = setup.service.change({"weekStart": "sunday", "timeFormat": "24h", "defaultAlertMinutes": 30})
    assert (result["weekStart"], result["timeFormat"], result["refreshMinutes"]) == ("sunday", "24h", 5)
    assert setup.sent == [result]
    assert setup.configs[-1].default_alert_minutes == 30
    after_restart = load_config(setup.path)
    assert (after_restart.week_start, after_restart.default_alert_minutes) == ("sunday", 30)
    assert "# Minutes between automatic refreshes." in setup.path.read_text(encoding="utf-8")


def test_change_counts_even_if_a_window_does_not_answer(tmp_path: Path) -> None:
    def broken(_settings: dict[str, Any]) -> None:
        raise RuntimeError("window closed")

    path = tmp_path / "config.toml"
    service = SettingsService(path, load_config(path), on_change=broken)
    assert service.change({"weekStart": "sunday"})["weekStart"] == "sunday"
    assert load_config(path).week_start == "sunday"


def test_theme_follows_windows_unless_chosen(setup: Setup, monkeypatch: pytest.MonkeyPatch) -> None:
    assert setup.service.current()["theme"] == "system"  # also with a file from before the option
    assert setup.service.change({"theme": "light"})["theme"] == "light"
    assert load_config(setup.path).theme == "light"
    with pytest.raises(ValueError, match="not valid"):
        setup.service.change({"theme": "blue"})
    light, dark = theme.window_background("light"), theme.window_background("dark")
    assert light != dark
    for windows_light in (True, False):
        monkeypatch.setattr(theme, "windows_is_light", lambda value=windows_light: value)
        assert theme.window_background("system") == (light if windows_light else dark)


def test_widget_and_autostart_options_do_not_touch_the_file(setup: Setup, run_key: dict[str, bool]) -> None:
    before = setup.path.read_bytes()
    result = setup.service.change({"zoom": 1.25, "edgeHide": False, "autostart": True})
    assert (result["zoom"], result["edgeHide"], result["autostart"]) == (1.25, False, True)
    assert (setup.widget.zoom, setup.widget.edge_hide, run_key["on"]) == (1.25, False, True)
    assert setup.path.read_bytes() == before
    assert setup.configs == []


@pytest.mark.parametrize(
    "bad",
    [{"weekStart": "friday"}, {"refreshMinutes": 0}, {"zoom": 9}, {"width": 500}, {"defaultCalendar": None}],
)
def test_wrong_values_are_refused(setup: Setup, bad: dict[str, Any]) -> None:
    before = setup.path.read_bytes()
    with pytest.raises(ValueError, match="not valid"):
        setup.service.change(bad)
    assert setup.path.read_bytes() == before
    assert setup.sent == []


def test_older_file_gains_the_new_keys(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    path.write_text(
        '\ufeffrefresh_minutes = 15\ngoogle_calendar_ids = [\n  "a#holiday@group",\n]\n', encoding="utf-8"
    )
    write_config(path, {"default_calendar": 'odd "id" \\ è#1', "refresh_minutes": 30})
    config = load_config(path)
    assert config.default_calendar == 'odd "id" \\ è#1'
    assert config.refresh_minutes == 30
    assert config.google_calendar_ids == ["a#holiday@group"]


@pytest.mark.parametrize("text", ["refresh_minutes = = 5\n", "[mine]\nx = 1\n"])
def test_a_file_that_cannot_be_changed_safely_is_left_alone(tmp_path: Path, text: str) -> None:
    path = tmp_path / "config.toml"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ServiceError):
        write_config(path, {"week_start": "sunday"})
    assert path.read_text(encoding="utf-8") == text


def test_page_gets_the_settings_safely() -> None:
    html = ui_html(settings={"defaultCalendar": "</script><b>"})
    assert '__WINDAR_SETTINGS__ = {"defaultCalendar": "\\u003c/script>' in html


def test_bridge_opens_only_known_folders(tmp_path: Path, setup: Setup) -> None:
    env = Env(tmp_path)
    opened: list[str] = []
    api = Api(env.sync, env.sync._google_auth, settings=setup.service, open_folder=opened.append)
    assert api.settings()["openingView"] == "week"
    assert api.change_settings({"openingView": "month"})["openingView"] == "month"
    assert api.settings()["topBar"] == "full"
    assert api.change_settings({"topBar": "narrow"})["topBar"] == "narrow"
    with pytest.raises(ValueError, match="not valid"):
        api.change_settings({"topBar": "huge"})
    api.open_folder("logs")
    with pytest.raises(ValueError, match="Unknown folder"):
        api.open_folder("C:/Windows")
    assert opened == ["logs"]


class FakeHotkeys:
    def __init__(self, taken: set[str]) -> None:
        self.taken = taken
        self.active: dict[str, str] = {}

    def set(self, shortcuts: dict[str, str]) -> list[str]:
        self.active = {name: keys for name, keys in shortcuts.items() if keys not in self.taken}
        return [name for name in shortcuts if name not in self.active]


def shortcuts_setup(folder: Path, taken: set[str]) -> tuple[SettingsService, FakeHotkeys, Path]:
    path, hotkeys = folder / "config.toml", FakeHotkeys(taken)
    config = load_config(path)
    hotkeys.set(config.global_shortcuts())
    return SettingsService(path, config, use_shortcuts=hotkeys.set), hotkeys, path


def test_shortcuts_are_turned_on_and_off_and_changed(tmp_path: Path) -> None:
    service, hotkeys, path = shortcuts_setup(tmp_path, set())
    assert hotkeys.active == {"new-event": "Ctrl+Alt+N"}
    service.change({"shortcuts": {"new-task": "Ctrl+Alt+K", "app-week": "Shift+W"}})
    service.change({"shortcutsOff": ["new-event", "app-print"]})
    assert hotkeys.active == {
        "new-task": "Ctrl+Alt+K",
        "open": "Ctrl+Alt+W",
        "today": "Ctrl+Alt+G",
        "search": "Ctrl+Alt+F",
    }
    after_restart = load_config(path)
    assert after_restart.shortcuts == {"new-task": "Ctrl+Alt+K", "app-week": "Shift+W"}
    assert after_restart.global_shortcuts() == hotkeys.active


def test_keys_of_another_program_are_refused(tmp_path: Path) -> None:
    service, hotkeys, path = shortcuts_setup(tmp_path, {"Ctrl+Alt+K"})
    before = path.read_bytes()
    with pytest.raises(ServiceError, match=r"Ctrl\+Alt\+K is already used by another program"):
        service.change({"shortcuts": {"new-event": "Ctrl+Alt+K"}})
    assert path.read_bytes() == before
    assert hotkeys.active == {"new-event": "Ctrl+Alt+N"}


def test_a_shortcut_taken_since_the_start_does_not_stop_the_others(tmp_path: Path) -> None:
    service, hotkeys, _ = shortcuts_setup(tmp_path, {"Ctrl+Alt+N"})
    service.change({"shortcutsOff": ["open", "today", "search"]})
    assert hotkeys.active == {"new-task": "Ctrl+Alt+T"}


@pytest.mark.parametrize(
    "bad",
    [
        {"shortcuts": {"new-event": "N"}},
        {"shortcuts": {"new-event": "Shift+N"}},
        {"shortcuts": {"app-week": "Enter"}},
        {"shortcuts": {"format": "Ctrl+Alt+K"}},
        {"shortcutsOff": ["format"]},
    ],
)
def test_wrong_shortcuts_are_refused(setup: Setup, bad: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match="not valid"):
        setup.service.change(bad)


def test_the_shortcut_of_older_files_is_kept(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    path.write_text('new_event_shortcut = "Ctrl+Alt+E"\n', encoding="utf-8")
    assert load_config(path).global_shortcuts() == {"new-event": "Ctrl+Alt+E"}
    SettingsService(path, load_config(path)).change({"shortcuts": {}})
    assert load_config(path).global_shortcuts() == {"new-event": "Ctrl+Alt+N"}
    path.write_text('new_event_shortcut = ""\n', encoding="utf-8")
    assert load_config(path).global_shortcuts() == {}
