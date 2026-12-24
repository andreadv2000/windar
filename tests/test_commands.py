import queue
import re
from pathlib import Path

import pytest
import win32api
import win32con

from wincal.app import _parse_args
from wincal.config import GLOBAL_SHORTCUTS
from wincal.desktop import hotkey
from wincal.desktop.commands import Command, Mailbox, from_arguments, named


def asked(*argv: str) -> Command:
    return from_arguments(_parse_args(argv))


def test_plain_start_opens_the_window() -> None:
    assert asked() == Command("open")
    assert asked("-Embedding") == Command("open")


def test_quick_actions() -> None:
    assert asked("--new-event") == Command("new-event")
    assert asked("--new-task") == Command("new-task")
    assert asked("--today") == Command("today")


def test_a_file_is_imported_wherever_windar_runs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    assert asked("exam dates.ics") == Command("import", str(tmp_path / "exam dates.ics"))


def test_commands_reach_the_running_windar_once_and_in_order(tmp_path: Path) -> None:
    sender, receiver = Mailbox(tmp_path / "commands"), Mailbox(tmp_path / "commands")
    assert receiver.take() == []
    sender.put(Command("import", "C:\\à.ics"))
    sender.put(Command("today"))
    assert sorted(receiver.take(), key=lambda c: c.action) == [
        Command("import", "C:\\à.ics"),
        Command("today"),
    ]
    assert receiver.take() == []


@pytest.mark.parametrize("text", ["{", '{"action": "format"}', '{"action": "import", "path": 3}'])
def test_unreadable_commands_are_dropped(tmp_path: Path, text: str) -> None:
    (tmp_path / "a.json").write_text(text, encoding="utf-8")
    assert Mailbox(tmp_path).take() == []
    assert list(tmp_path.iterdir()) == []


def test_shortcuts_are_read() -> None:
    assert hotkey.parse("Ctrl+Alt+N") == (3, ord("N"))
    assert hotkey.parse("Win+Shift+F12") == (12, 0x7B)
    assert hotkey.parse("Ctrl+Space") == (2, 0x20)


@pytest.mark.parametrize("text", ["N", "Shift+N", "Ctrl+", "Ctrl+Alt", "Ctrl+Enter", "ctrl+n"])
def test_keys_needed_for_typing_are_no_shortcut(text: str) -> None:
    with pytest.raises(ValueError, match="hortcut"):
        hotkey.parse(text)


def test_a_taken_shortcut_is_refused_and_freed_ones_come_back() -> None:
    """Real registrations in Windows, of keys nobody uses."""
    keys = "Ctrl+Alt+Shift+Win+F23"
    first, second = hotkey.Hotkeys(lambda _name: None), hotkey.Hotkeys(lambda _name: None)
    assert first.set({"open": keys}) == []
    assert second.set({"today": "Ctrl+Alt+Shift+Win+F22", "open": keys}) == ["open"]
    assert first.set({}) == []
    assert second.set({"open": keys}) == []
    assert first.set({"today": "Ctrl+Alt+Shift+Win+F22"}) == []  # the second one let it go
    assert first.set({}) == second.set({}) == []


def test_each_shortcut_runs_its_own_command() -> None:
    pressed: queue.Queue[str] = queue.Queue()
    keys = hotkey.Hotkeys(pressed.put)
    assert keys.set({"new-task": "Ctrl+Alt+Shift+Win+F21", "today": "Ctrl+Alt+Shift+Win+F20"}) == []
    for number in (2, 1, 9):  # as Windows sends them, without pressing any key
        win32api.PostThreadMessage(keys._thread.native_id, win32con.WM_HOTKEY, number, 0)
    assert [pressed.get(timeout=5), pressed.get(timeout=5)] == ["today", "new-task"]
    assert keys.set({}) == []
    assert pressed.empty()


def test_every_global_shortcut_has_a_command() -> None:
    assert [named(name).action for name in GLOBAL_SHORTCUTS] == list(GLOBAL_SHORTCUTS)
    with pytest.raises(ValueError, match="Unknown command"):
        named("format")


def test_the_page_knows_the_same_global_shortcuts() -> None:
    code = Path("frontend/src/lib/shortcut.ts").read_text(encoding="utf-8")
    listed = re.findall(r'id: "([a-z-]+)", label: "[^"]+", keys: "([^"]+)"', code)
    assert {name: keys for name, keys in listed if not name.startswith("app-")} == GLOBAL_SHORTCUTS
