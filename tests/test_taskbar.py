import subprocess
import sys
import time
from typing import Any
from unittest.mock import MagicMock

import pytest

from wincal import app, paths
from wincal.config import AppConfig
from wincal.desktop import icon, shortcuts, taskbar, theme


class Explorer:
    """Stands in for Windows: the process that draws the taskbar."""

    def __init__(
        self, monkeypatch: pytest.MonkeyPatch, *, comes_back: bool = True, copying: bool = False
    ) -> None:
        self.pid: int | None = 10
        self.stopped: list[int] = []
        self.started = 0
        self.comes_back = comes_back
        monkeypatch.setattr(taskbar, "_shell_process", lambda: self.pid)
        monkeypatch.setattr(taskbar, "_is_moving_files", lambda: copying)
        monkeypatch.setattr(taskbar, "_stop", self.stop)
        monkeypatch.setattr(taskbar, "_start", self.start)
        monkeypatch.setattr(time, "sleep", lambda _seconds: None)

    def stop(self, pid: int) -> None:
        self.stopped.append(pid)
        self.pid = pid + 1 if self.comes_back else None

    def start(self) -> None:
        self.started += 1


def test_windows_brings_the_taskbar_back(monkeypatch: pytest.MonkeyPatch) -> None:
    explorer = Explorer(monkeypatch)
    assert taskbar.restart()
    assert (explorer.stopped, explorer.started) == ([10], 0)


def test_the_taskbar_is_started_if_windows_does_not(monkeypatch: pytest.MonkeyPatch) -> None:
    explorer = Explorer(monkeypatch, comes_back=False)
    taskbar.restart()
    assert explorer.started == 1


def test_copying_files_is_never_interrupted(monkeypatch: pytest.MonkeyPatch) -> None:
    explorer = Explorer(monkeypatch, copying=True)
    assert not taskbar.restart()
    assert explorer.stopped == []


def test_nothing_happens_without_a_taskbar(monkeypatch: pytest.MonkeyPatch) -> None:
    explorer = Explorer(monkeypatch)
    explorer.pid = None
    assert not taskbar.restart()
    assert (explorer.stopped, explorer.started) == ([], 0)


def test_the_real_taskbar_is_found_and_left_alone() -> None:
    pid = taskbar._shell_process()
    assert pid is None or pid > 0
    assert taskbar._is_moving_files() in (True, False)


@pytest.fixture
def restarts(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    monkeypatch.setattr(app, "_write_jump_list", lambda _path: None)
    monkeypatch.setattr(shortcuts, "set_icon", lambda *_args: 0)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(taskbar, "restart_soon", restarts := MagicMock())
    return restarts


def _settings(monkeypatch: pytest.MonkeyPatch, tmp_path: Any, **options: Any) -> Any:
    monkeypatch.setattr(paths, "config_dir", lambda: tmp_path)
    (tmp_path / "config.toml").write_text('theme = "dark"\n', encoding="utf-8")
    holder = {"icon": icon.icon_path(False)}
    return app._make_settings(AppConfig(theme="dark", **options), MagicMock(), holder)


def test_only_a_theme_chosen_in_windar_restarts_the_taskbar(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Any, restarts: MagicMock
) -> None:
    settings = _settings(monkeypatch, tmp_path, refresh_taskbar=True)
    settings.change({"weekStart": "sunday"})
    settings.change({"theme": "dark"})  # the icon is the same
    settings.announce()
    restarts.assert_not_called()
    settings.change({"theme": "light"})
    restarts.assert_called_once_with()


def test_a_theme_changed_by_windows_does_not_restart_the_taskbar(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Any, restarts: MagicMock
) -> None:
    light = {"now": False}
    monkeypatch.setattr(theme, "windows_is_light", lambda: light["now"])
    settings = _settings(monkeypatch, tmp_path, refresh_taskbar=True)
    settings.change({"theme": "system"})
    light["now"] = True
    settings.announce()
    restarts.assert_not_called()


def test_the_taskbar_is_left_alone_unless_asked(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Any, restarts: MagicMock
) -> None:
    settings = _settings(monkeypatch, tmp_path)
    assert settings.current()["refreshTaskbar"] is False
    settings.change({"theme": "light"})
    settings.change({"refreshTaskbar": True})  # turning it on restarts nothing by itself
    restarts.assert_not_called()


def test_the_taskbar_is_left_alone_while_developing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Any, restarts: MagicMock
) -> None:
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    _settings(monkeypatch, tmp_path, refresh_taskbar=True).change({"theme": "light"})
    restarts.assert_not_called()


def test_explorer_is_closed_with_the_code_that_makes_windows_reopen_it() -> None:
    with subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"]) as process:
        taskbar._stop(process.pid)
        assert process.wait(10) == 0xFFFFFFFF
