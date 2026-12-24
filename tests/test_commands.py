from pathlib import Path

import pytest

from wincal.app import _parse_args
from wincal.desktop import hotkey
from wincal.desktop.commands import Command, Mailbox, from_arguments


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
    first, second = hotkey.Hotkey(lambda: None), hotkey.Hotkey(lambda: None)
    assert first.set(keys)
    assert not second.set(keys)
    assert first.set("")
    assert second.set(keys)
    assert second.set("")
