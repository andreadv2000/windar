"""The widget's slide-in drawer at the screen edge: the parts that need no window."""

import itertools

from wincal.desktop.edge import (
    FRAME_S,
    ease_in_cubic,
    ease_out_cubic,
    near,
    slide,
    spot,
    touches_edge,
)


def test_spot_shows_inside_the_work_area_and_hides_past_the_monitor() -> None:
    target = spot(monitor=(0, 0, 1920, 1200), work=(0, 0, 1920, 1152), width=624, margin=30)
    assert target.shown_x == 1920 - 624 - 30
    assert target.hidden_x == 1920
    assert target.edge_x == 1920


def test_only_the_edge_beside_the_widget_opens_it() -> None:
    assert touches_edge((1919, 300), edge_x=1920, top=76, bottom=1158, edge_px=2)
    assert touches_edge((1918, 76), edge_x=1920, top=76, bottom=1158, edge_px=2)
    assert not touches_edge((1915, 300), edge_x=1920, top=76, bottom=1158, edge_px=2)  # not at the edge
    assert not touches_edge((1919, 40), edge_x=1920, top=76, bottom=1158, edge_px=2)  # above it


def test_near_allows_a_margin_around_the_widget() -> None:
    rect = (1266, 76, 1890, 1158)
    assert near((1500, 500), rect, 30)
    assert near((1240, 60), rect, 30)
    assert not near((1200, 500), rect, 30)


def test_slide_eases_and_ends_on_target() -> None:
    xs = slide(1920, 1266, 0.2, ease_out_cubic)
    assert len(xs) == round(0.2 / FRAME_S)
    assert xs[-1] == 1266
    assert all(a >= b for a, b in itertools.pairwise(xs))  # always towards the target
    assert 1920 - xs[0] > xs[-2] - xs[-1]  # fast at first, slow at the end
    back = slide(1266, 1920, 0.17, ease_in_cubic)
    assert back[-1] == 1920
    assert back[0] - 1266 < back[-1] - back[-2]  # slow at first, fast at the end
    assert slide(5, 9, 0, ease_out_cubic) == [9]
