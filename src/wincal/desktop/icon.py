"""The Windar icon: a W folded like a ribbon, on a dark tile for the dark theme and a white one for the
light theme. The files hold every size Windows asks for (`Logo.svelte` draws the same shapes)."""

from pathlib import Path

from PIL import Image

_ICONS = Path(__file__).resolve().parents[1] / "icons"  # also in the PyInstaller bundle (windar.spec)


def icon_path(light: bool) -> Path:
    return _ICONS / ("windar-light.ico" if light else "windar-dark.ico")


def icon_image(light: bool, size: int = 64) -> Image.Image:
    """One of the sizes in the file, for the notification area."""
    with Image.open(icon_path(light)) as ico:
        ico.size = (size, size)  # type: ignore[misc]  # how Pillow picks an .ico size
        return ico.convert("RGBA")
