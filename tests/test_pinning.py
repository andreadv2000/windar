"""Pinning the widget again after Explorer restarts, with hidden windows standing in for the desktop's."""

import time
from collections.abc import Callable, Iterator

import pytest
import win32con
import win32gui

from wincal.desktop import pinning


def _hidden_window() -> int:
    style = win32con.WS_POPUP
    return int(win32gui.CreateWindowEx(0, "STATIC", "wincal-test", style, 0, 0, 10, 10, 0, 0, 0, None))


def _owner(hwnd: int) -> int:
    return win32gui.GetWindow(hwnd, win32con.GW_OWNER)


@pytest.fixture
def make_window() -> Iterator[Callable[[], int]]:
    made: list[int] = []

    def make() -> int:
        made.append(_hidden_window())
        return made[-1]

    yield make
    for hwnd in reversed(made):
        if win32gui.IsWindow(hwnd):
            win32gui.DestroyWindow(hwnd)


@pytest.fixture
def desktop(monkeypatch: pytest.MonkeyPatch) -> dict[str, int]:
    """The desktop host window that `pinning` sees; 0 while Explorer is not running."""
    current = {"hwnd": 0}
    monkeypatch.setattr(pinning, "desktop_host", lambda: current["hwnd"])
    return current


def test_widget_without_owner_is_pinned_to_the_new_desktop(
    make_window: Callable[[], int], desktop: dict[str, int]
) -> None:
    widget = make_window()
    desktop["hwnd"] = make_window()
    assert pinning.repin_if_orphaned(widget)
    assert _owner(widget) == desktop["hwnd"]


def test_pinned_widget_is_left_alone(
    make_window: Callable[[], int], desktop: dict[str, int], monkeypatch: pytest.MonkeyPatch
) -> None:
    widget = make_window()
    first = desktop["hwnd"] = make_window()
    pinning.pin_to_desktop(widget)
    desktop["hwnd"] = make_window()  # another candidate shows up while the owner is still alive
    lowered: list[int] = []
    monkeypatch.setattr(pinning, "send_to_bottom", lowered.append)
    assert not pinning.repin_if_orphaned(widget)
    assert _owner(widget) == first
    assert lowered == []


def test_nothing_happens_until_the_desktop_is_back(
    make_window: Callable[[], int],
    desktop: dict[str, int],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    widget = make_window()
    lowered: list[int] = []
    monkeypatch.setattr(pinning, "send_to_bottom", lowered.append)
    assert not pinning.repin_if_orphaned(widget)
    assert lowered == []
    assert caplog.records == []  # it is checked twice a second: no log line each time


def test_keep_down_retries_until_the_desktop_is_back(
    make_window: Callable[[], int], desktop: dict[str, int], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pinning, "_KEEP_DOWN_INTERVAL_S", 0.01)
    widget, host = make_window(), make_window()
    keep_down = pinning.KeepDown(widget)
    keep_down.start()
    try:
        _pump_for(0.1)
        assert _owner(widget) == 0  # Explorer still down
        desktop["hwnd"] = host
        _pump_for(2, until=lambda: _owner(widget) == host)
        assert _owner(widget) == host
    finally:
        keep_down.stop()
        _pump_for(0.1)


def _pump_for(seconds: float, until: Callable[[], bool] = lambda: False) -> None:
    """Handle window messages: the other thread's calls on our windows wait for this thread to answer."""
    end = time.monotonic() + seconds
    while time.monotonic() < end and not until():
        win32gui.PumpWaitingMessages()
        time.sleep(0.005)
