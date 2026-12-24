from wincal.config import WindowState
from wincal.desktop.sizing import (
    MAX_WIDTH,
    MIN_HEIGHT,
    base_from_window,
    clamp_base,
    nearest_zoom,
    window_size,
)


def test_base_size_is_kept_in_bounds() -> None:
    assert clamp_base(100, 100) == (360, MIN_HEIGHT)
    assert clamp_base(5000, 900.4) == (MAX_WIDTH, 900)


def test_dragging_a_zoomed_widget_stores_the_unzoomed_size() -> None:
    assert base_from_window(750, 1290, 1.5) == (500, 860)


def test_window_size_includes_zoom_and_display_scale() -> None:
    assert window_size((492, 860), 1.25, 1.5) == (922, 1612)


def test_zoom_snaps_to_the_menu_steps() -> None:
    assert nearest_zoom(1.12) == 1.1
    assert nearest_zoom(3) == 1.5


def test_old_state_files_still_load() -> None:
    state = WindowState.model_validate_json('{"x": 10, "y": 20}')
    assert (state.width, state.height, state.zoom) == (None, None, 1.0)
