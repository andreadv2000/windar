"""Windows 11 notifications (toasts) for the three notices: reminder, event starting, task due.

Windows shows the app's name and icon from a registration under HKCU\\Software\\Classes\\AppUserModelId,
written at start-up. Buttons call back into the app while it runs.
"""

import hashlib
import logging
import sys
import winreg
from collections.abc import Callable
from datetime import date
from pathlib import Path

from windows_toasts import (
    InteractableWindowsToaster,
    Toast,
    ToastActivatedEventArgs,
    ToastButton,
    ToastButtonColour,
    ToastInputSelectionBox,
    ToastScenario,
    ToastSelection,
    ToastSystemButton,
    ToastSystemButtonAction,
)
from windows_toasts.register_hkey_aumid import read_activator_clsid, register_hkey

from ..i18n import tr
from ..notifications import Notice, lead_time

log = logging.getLogger(__name__)

APP_ID = "Windar.CalendarWidget"
APP_NAME = "Windar"
SNOOZE_CHOICES = (5, 10, 15, 30, 60)
SEP = " · "  # middle dot


def _minutes_label(minutes: int) -> str:
    return tr("1 hour") if minutes == 60 else tr("{n} minutes", n=minutes)  # noqa: PLR2004


def build_toast(notice: Notice) -> Toast:
    """The toast for a notice, laid out like the widget's design: what, when, where, then the buttons."""
    if notice.kind == "reminder":
        lines = [notice.title, f"{lead_time(notice.minutes_before)}{SEP}{notice.when}", _where(notice)]
        choices = [ToastSelection(str(m), _minutes_label(m)) for m in SNOOZE_CHOICES]
        remind_in = ToastInputSelectionBox("snoozeTime", tr("Remind me in"), choices, choices[0])
        return Toast(
            text_fields=[line for line in lines if line],
            inputs=[remind_in],
            actions=[
                ToastSystemButton(
                    ToastSystemButtonAction.Snooze,
                    tr("Snooze"),
                    relatedInput=remind_in,
                    colour=ToastButtonColour.Red,
                ),
                ToastSystemButton(ToastSystemButtonAction.Dismiss, tr("Dismiss")),
            ],
            scenario=ToastScenario.Reminder,  # stays on screen until answered
            launch_action=f"open:{notice.day}",
            tag=_tag(notice),
        )
    if notice.kind == "start":
        lines = [notice.title, f"{tr('Now')}{SEP}{notice.when}", _where(notice)]
        return Toast(
            text_fields=[line for line in lines if line],
            actions=[
                ToastButton(tr("Open"), arguments=f"open:{notice.day}", colour=ToastButtonColour.Red),
                ToastSystemButton(ToastSystemButtonAction.Dismiss, tr("Dismiss")),
            ],
            launch_action=f"open:{notice.day}",
            tag=_tag(notice),
        )
    due = SEP.join((tr("Due now"), tr("Today, {time}", time=notice.when))) + (
        f"{SEP}{notice.detail}" if notice.detail else ""
    )
    return Toast(
        text_fields=[notice.title, due],
        actions=[
            ToastButton(tr("Complete"), arguments=f"complete:{notice.task_id}", colour=ToastButtonColour.Red),
            ToastSystemButton(ToastSystemButtonAction.Snooze, tr("Snooze")),
        ],
        launch_action=f"open:{notice.day}",
        tag=_tag(notice),
    )


def _where(notice: Notice) -> str | None:
    """Calendar and place: "University · Room 1.07"."""
    parts = [p for p in (notice.detail, notice.location) if p]
    return SEP.join(parts) or None


def _tag(notice: Notice) -> str:
    """Windows limits tags to 64 characters; one tag per item and kind replaces an earlier toast."""
    return hashlib.sha256(notice.key.encode()).hexdigest()[:16]


def set_icon(icon: Path) -> None:
    """The icon of the next notifications, after a change of theme."""
    key = rf"Software\Classes\AppUserModelId\{APP_ID}"
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key, 0, winreg.KEY_SET_VALUE) as opened:
            winreg.SetValueEx(opened, "IconUri", 0, winreg.REG_SZ, str(icon))
    except OSError:
        log.warning("Could not change the notifications' icon", exc_info=True)


def _activator() -> bool | Path:
    """Installed app: Windows may start Windar.exe for a click on an older toast ("-Embedding" is added).

    From source there is no program to start, so only a running Windar gets the clicks; an installed
    Windar's command is left as it is (False) rather than replaced by an empty one (True).
    """
    if getattr(sys, "frozen", False):
        return Path(sys.executable)
    return read_activator_clsid(APP_ID) is None


class Toaster:
    def __init__(
        self, icon: Path, on_open: Callable[[date], None], on_complete: Callable[[str], None]
    ) -> None:
        self._on_open = on_open
        self._on_complete = on_complete
        try:
            register_hkey(APP_ID, APP_NAME, icon, activator=_activator())
        except (OSError, ValueError):
            log.warning("Could not register the notification app id", exc_info=True)
        self._listener = InteractableWindowsToaster(APP_NAME, APP_ID)
        """Only receives clicks; see `show` for why it does not show the toasts."""
        try:
            # Also buttons of toasts already in the notification center.
            self._listener.on_activated = self._activated
        except (OSError, ValueError):
            log.warning("Notification buttons only work while the toast is on screen", exc_info=True)

    def show(self, notice: Notice) -> None:
        """Works from any thread. Windows ties a notifier to the COM apartment of the thread that made it, if
        that is single-threaded, as the main thread is once pythoncom is imported: so each toast gets its own.
        """
        toast = build_toast(notice)
        toast.on_activated = self._activated
        InteractableWindowsToaster(APP_NAME, APP_ID).show_toast(toast)
        log.info("Notification shown: %s at %s", notice.kind, notice.at)

    def _activated(self, args: ToastActivatedEventArgs) -> None:
        action, _, value = (args.arguments or "").partition(":")
        try:
            if action == "open" and value:
                self._on_open(date.fromisoformat(value))
            elif action == "complete" and value:
                self._on_complete(value)
        except Exception:
            log.exception("Notification action %r failed", args.arguments)
