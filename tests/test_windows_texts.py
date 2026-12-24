"""Languages, regional formats and the jump list."""

import re
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest

from wincal import i18n
from wincal.config import AppConfig
from wincal.desktop import jumplist, region
from wincal.desktop.toasts import build_toast
from wincal.i18n import tr
from wincal.notifications import Notice, lead_time


@pytest.fixture
def italian() -> Iterator[None]:
    i18n.set_language(AppConfig(language="it"))
    yield
    i18n.set_language(AppConfig(language="en"))


def test_every_text_has_an_italian_one() -> None:
    source = "".join(p.read_text(encoding="utf-8") for p in Path("src/wincal").rglob("*.py"))
    used = set(re.findall(r'\b(?:tr|text|item)\(\s*"([^"]+)"', source))
    assert len(used) > 15
    assert used - i18n._ITALIAN.keys() == set()


def test_translations_keep_their_values() -> None:
    for english, italian_text in i18n._ITALIAN.items():
        assert re.findall(r"{\w+}", english) == re.findall(r"{\w+}", italian_text)


@pytest.mark.usefixtures("italian")
def test_italian_notifications() -> None:
    assert [lead_time(m) for m in (1, 10, 60, 120, 1440)] == [
        "Tra 1 minuto",
        "Tra 10 minuti",
        "Tra 1 ora",
        "Tra 2 ore",
        "Tra 1 giorno",
    ]
    notice = Notice("task", "k", datetime.now(UTC), "Spesa", "18:00", task_id="1")
    assert build_toast(notice).text_fields == ["Spesa", "Scade adesso · Oggi, 18:00"]


def test_system_language_is_that_of_windows(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(i18n, "ui_language", lambda: "it")
    i18n.set_language(AppConfig())
    assert tr("Quit") == "Esci"
    i18n.set_language(AppConfig(language="en"))
    assert tr("Quit") == "Quit"


def test_accent_shades() -> None:
    palette = bytes.fromhex("FB9D8B00F4676200EF273300E8112300D20E1E009E0912006F03060069797E00")
    assert region.accent_shades(palette) == ("#d20e1e", "#f46762")
    assert region.accent_shades(b"") is None


def test_windows_answers() -> None:
    info = region.windows_info()
    assert "y" in info.short_date
    assert info.week_start in {"monday", "sunday", "saturday"}


def test_jump_list_is_accepted_by_windows() -> None:
    """For a made-up app, so the real one keeps its own."""
    assert jumplist.update("Windar.Test.JumpList", r"C:\Windows\notepad.exe")
