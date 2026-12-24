import win32con
import win32gui

from wincal.config import MainWindowState
from wincal.desktop.frame import HTMAXBUTTON, NativeFrame, hit_test
from wincal.desktop.mainwindow import initial_rect

WORK = (0, 0, 1920, 1040)


def test_first_start_is_centred_at_the_default_size() -> None:
    assert initial_rect(MainWindowState(), WORK, 1.0) == (320, 110, 1600, 930)


def test_saved_frame_is_kept_on_screen() -> None:
    state = MainWindowState(x=1500, y=-50, width=1000, height=700)
    assert initial_rect(state, WORK, 1.0) == (920, 0, 1920, 700)


def test_default_size_fits_a_small_screen() -> None:
    left, top, right, bottom = initial_rect(MainWindowState(), (0, 0, 1366, 728), 1.25)
    assert (right - left, bottom - top) == (1366, 728)


WINDOW = (100, 50, 1100, 850)
BUTTON = (908, 0, 954, 32)


def at(x: int, y: int, *, zoomed: bool = False) -> int:
    return hit_test((x, y), WINDOW, BUTTON, scale=1.0, zoomed=zoomed)


def test_windows_is_told_where_the_maximize_button_is() -> None:
    assert at(1020, 65) == HTMAXBUTTON
    assert at(1060, 65) == 0  # the Close button
    assert at(1020, 90) == 0


def test_the_top_edge_resizes_also_above_the_button() -> None:
    assert at(500, 51) == win32con.HTTOP
    assert at(1020, 51) == win32con.HTTOP
    assert at(101, 51) == win32con.HTTOPLEFT
    assert at(1099, 51) == win32con.HTTOPRIGHT


def test_a_maximized_window_has_no_top_edge() -> None:
    assert at(500, 50, zoomed=True) == 0
    assert at(1020, 50, zoomed=True) == HTMAXBUTTON


def test_the_small_windows_over_the_page_have_no_surface_to_hide_it_with() -> None:
    hwnd = win32gui.CreateWindowEx(
        0, "Static", "", win32con.WS_OVERLAPPEDWINDOW, 0, 0, 300, 200, 0, 0, 0, None
    )
    try:
        frame = NativeFrame()
        assert frame.attach(hwnd)
        areas: list[int] = []
        win32gui.EnumChildWindows(hwnd, lambda child, found: found.append(child), areas)
        assert len(areas) == 2
        for area in areas:
            style = win32gui.GetWindowLong(area, win32con.GWL_EXSTYLE)
            assert style & win32con.WS_EX_LAYERED
            assert style & 0x00200000  # WS_EX_NOREDIRECTIONBITMAP
    finally:
        win32gui.DestroyWindow(hwnd)
