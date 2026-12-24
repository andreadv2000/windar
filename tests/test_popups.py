from typing import Any
from unittest.mock import Mock

from wincal.desktop.popups import Popup, Popups, fit_taller


def test_open_windows_get_new_settings_even_if_one_is_closing() -> None:
    popups = Popups(Mock(), anchor=lambda: 0, dev=False)
    closing: Any = Mock()
    closing.evaluate_js.side_effect = RuntimeError("closed")
    details: Any = Mock()
    popups._open = {"a": Popup("a", closing, "A", None), "b": Popup("b", details, "B", None)}
    popups.send_settings({"theme": "light"})
    assert '__windarSettings({"theme": "light"})' in details.evaluate_js.call_args.args[0]


def test_grows_in_place_when_there_is_room() -> None:
    assert fit_taller(100, 420, 600, 0, 1200) == (100, 600)


def test_moves_up_to_stay_on_screen() -> None:
    # Opened low: 900 + 600 would pass the bottom (1200), so it moves up to 600.
    assert fit_taller(900, 420, 600, 0, 1200) == (600, 600)


def test_never_taller_than_the_screen() -> None:
    assert fit_taller(500, 420, 5000, 40, 1160) == (40, 1120)


def test_never_shrinks() -> None:
    assert fit_taller(100, 420, 300, 0, 1200) is None
