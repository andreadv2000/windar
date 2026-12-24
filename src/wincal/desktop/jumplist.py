"""The jump list: a right click on Windar's taskbar icon offers a new event, a new task and today."""

import logging
from pathlib import Path
from typing import Any

import pythoncom
from win32com.propsys import propsys, pscon
from win32com.shell import shell

from ..i18n import tr
from .commands import FLAGS, Action

log = logging.getLogger(__name__)

_TITLES: dict[Action, str] = {"new-event": "New event", "new-task": "New task", "today": "Today"}


def _link(program: str, action: Action, title: str, icon: Path | None) -> Any:  # noqa: ANN401 (COM)
    link: Any = pythoncom.CoCreateInstance(
        shell.CLSID_ShellLink, None, pythoncom.CLSCTX_INPROC_SERVER, shell.IID_IShellLink
    )
    link.SetPath(program)
    link.SetArguments(f"--{action}")
    link.SetIconLocation(str(icon or program), 0)
    link.SetDescription(title)
    store = link.QueryInterface(propsys.IID_IPropertyStore)
    store.SetValue(pscon.PKEY_Title, propsys.PROPVARIANTType(title, pythoncom.VT_LPWSTR))
    store.Commit()
    return link


def update(app_id: str, program: str, icon: Path | None = None) -> bool:
    """Write the list in the current language. `program`: the installed Windar.exe, whose icon is used
    without an `icon`."""
    pythoncom.CoInitialize()
    try:
        tasks: Any = pythoncom.CoCreateInstance(
            shell.CLSID_EnumerableObjectCollection,
            None,
            pythoncom.CLSCTX_INPROC_SERVER,
            shell.IID_IObjectCollection,
        )
        for action in FLAGS:
            tasks.AddObject(_link(program, action, tr(_TITLES[action]), icon))
        jump_list: Any = pythoncom.CoCreateInstance(
            shell.CLSID_DestinationList,
            None,
            pythoncom.CLSCTX_INPROC_SERVER,
            shell.IID_ICustomDestinationList,
        )
        jump_list.SetAppID(app_id)
        jump_list.BeginList()
        jump_list.AddUserTasks(tasks)
        jump_list.CommitList()
    except pythoncom.com_error:
        log.warning("Could not write the taskbar's jump list", exc_info=True)
        return False
    finally:
        pythoncom.CoUninitialize()
    return True
