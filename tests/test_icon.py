import subprocess
import sys
import winreg
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
import pythoncom
from PIL import Image
from win32com.propsys import propsys, pscon
from win32com.shell import shell

from wincal import app
from wincal.desktop import icon, shortcuts, theme, toasts

NOTEPAD = r"C:\Windows\notepad.exe"
EXPLORER = r"C:\Windows\explorer.exe"


@pytest.fixture(autouse=True)
def _com() -> Iterator[None]:
    pythoncom.CoInitialize()
    yield
    pythoncom.CoUninitialize()


def _link(path: Path, program: str) -> None:
    link: Any = pythoncom.CoCreateInstance(
        shell.CLSID_ShellLink, None, pythoncom.CLSCTX_INPROC_SERVER, shell.IID_IShellLink
    )
    link.SetPath(program)
    link.SetIconLocation(program, 0)
    store = link.QueryInterface(propsys.IID_IPropertyStore)
    store.SetValue(pscon.PKEY_AppUserModel_ID, propsys.PROPVARIANTType("Windar.Test", pythoncom.VT_LPWSTR))
    store.Commit()
    link.QueryInterface(pythoncom.IID_IPersistFile).Save(str(path), True)


def _read(path: Path) -> tuple[str, str]:
    """The icon file and the app id of a shortcut."""
    link: Any = pythoncom.CoCreateInstance(
        shell.CLSID_ShellLink, None, pythoncom.CLSCTX_INPROC_SERVER, shell.IID_IShellLink
    )
    link.QueryInterface(pythoncom.IID_IPersistFile).Load(str(path))
    store = link.QueryInterface(propsys.IID_IPropertyStore)
    return link.GetIconLocation()[0], store.GetValue(pscon.PKEY_AppUserModel_ID).GetValue()


@pytest.mark.parametrize("light", [True, False])
def test_each_theme_has_an_icon_in_every_size_windows_asks_for(light: bool) -> None:
    with Image.open(icon.icon_path(light)) as ico:
        assert {(s, s) for s in (16, 20, 24, 32, 40, 48, 64, 128, 256)} <= ico.info["sizes"]
    img = icon.icon_image(light)
    assert img.size == (64, 64)
    assert img.getpixel((0, 0)) == (0, 0, 0, 0)
    assert img.getpixel((32, 6)) == ((255, 255, 255, 255) if light else (31, 31, 31, 255))


def test_system_theme_follows_windows(monkeypatch: pytest.MonkeyPatch) -> None:
    for windows in (True, False):
        monkeypatch.setattr(theme, "windows_is_light", lambda value=windows: value)
        assert theme.is_light("system") is windows
        assert theme.is_light("light")
        assert not theme.is_light("dark")


def test_only_shortcuts_to_windar_change_and_keep_their_app_id(tmp_path: Path) -> None:
    ours, other = tmp_path / "Windar.lnk", tmp_path / "Other.lnk"
    _link(ours, NOTEPAD)
    _link(other, EXPLORER)
    (tmp_path / "Broken.lnk").write_bytes(b"not a shortcut")
    path = icon.icon_path(True)

    assert shortcuts.set_icon(NOTEPAD, path, [tmp_path, tmp_path / "missing"]) == 1
    assert _read(ours) == (str(path), "Windar.Test")
    assert _read(other)[0] == EXPLORER
    assert shortcuts.set_icon(NOTEPAD, path, [tmp_path]) == 0  # already there: nothing is written


def test_notifications_take_the_icon(monkeypatch: pytest.MonkeyPatch) -> None:
    app_id = "Windar.Test.Icon"
    key = rf"Software\Classes\AppUserModelId\{app_id}"
    monkeypatch.setattr(toasts, "APP_ID", app_id)
    winreg.CreateKey(winreg.HKEY_CURRENT_USER, key).Close()
    try:
        toasts.set_icon(icon.icon_path(True))
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as opened:
            assert winreg.QueryValueEx(opened, "IconUri")[0] == str(icon.icon_path(True))
    finally:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, key)


def test_a_change_of_theme_reaches_window_and_tray_once(monkeypatch: pytest.MonkeyPatch) -> None:
    window, tray = MagicMock(), MagicMock()
    monkeypatch.setattr(toasts, "set_icon", notifications := MagicMock())
    holder = {"icon": icon.icon_path(False), "main": window, "tray": tray, "notifier": object()}

    app._use_icon(False, holder)
    window.set_icon.assert_not_called()  # another setting changed

    app._use_icon(True, holder)
    app._use_icon(True, holder)
    window.set_icon.assert_called_once_with(icon.icon_path(True))
    notifications.assert_called_once_with(icon.icon_path(True))
    assert tray.set_icon.call_args.args[0].tobytes() == icon.icon_image(True).tobytes()


def test_the_module_pywin32_loads_for_shortcuts_is_imported_by_name() -> None:
    """Else PyInstaller leaves it out, and only the installed Windar fails."""
    code = "import sys, wincal.desktop.shortcuts; sys.exit('win32timezone' not in sys.modules)"
    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0  # noqa: S603


def test_shortcuts_never_stop_windar(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _link(tmp_path / "Windar.lnk", NOTEPAD)
    monkeypatch.setattr(shortcuts, "_set_one", MagicMock(side_effect=ModuleNotFoundError("x")))
    assert shortcuts.set_icon(NOTEPAD, icon.icon_path(True), [tmp_path]) == 0
