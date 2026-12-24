"""Widget size: a base size in logical pixels (set by dragging the corner grip) times a zoom (tray menu).

The page lays out at the base size; the zoom scales everything (text, cards) and the window with it.
"""

ZOOMS = (0.8, 0.9, 1.0, 1.1, 1.25, 1.5)
MIN_WIDTH, MAX_WIDTH = 360, 1200
MIN_HEIGHT, MAX_HEIGHT = 400, 2400


def clamp_base(width: float, height: float) -> tuple[int, int]:
    return (
        round(min(max(width, MIN_WIDTH), MAX_WIDTH)),
        round(min(max(height, MIN_HEIGHT), MAX_HEIGHT)),
    )


def base_from_window(width: float, height: float, zoom: float) -> tuple[int, int]:
    """The base size for a window of `width` x `height` logical pixels shown at `zoom`."""
    return clamp_base(width / zoom, height / zoom)


def window_size(base: tuple[int, int], zoom: float, scale: float) -> tuple[int, int]:
    """The window size in physical pixels."""
    return round(base[0] * zoom * scale), round(base[1] * zoom * scale)


def nearest_zoom(value: float) -> float:
    return min(ZOOMS, key=lambda z: abs(z - value))
