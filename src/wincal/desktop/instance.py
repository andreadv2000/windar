"""One Windar per user session. Starting it again hands what it was asked to do to the one already running."""

import ctypes
import logging
import threading
from collections.abc import Callable

import win32api
import win32con
import win32event
import winerror

from .commands import Command, Mailbox

log = logging.getLogger(__name__)

MUTEX_NAME = "Local\\WinCalendarWidget"
OPEN_EVENT_NAME = "Local\\WindarOpenMainWindow"
ASFW_ANY = -1


class SingleInstance:
    def __init__(self, mailbox: Mailbox) -> None:
        self._mailbox = mailbox
        self._mutex = win32event.CreateMutex(None, False, MUTEX_NAME)  # type: ignore[arg-type]
        self.primary = win32api.GetLastError() != winerror.ERROR_ALREADY_EXISTS
        # Auto-reset: one SetEvent wakes the listener once.
        self._open = win32event.CreateEvent(None, False, False, OPEN_EVENT_NAME)
        if self.primary:
            mailbox.take()  # left by a launch that found a Windar just closing

    def ask(self, command: Command) -> None:
        """From a second launch: let the running Windar come to the front and do this."""
        self._mailbox.put(command)
        if not ctypes.windll.user32.AllowSetForegroundWindow(ASFW_ANY):
            log.debug("AllowSetForegroundWindow refused")
        win32event.SetEvent(self._open)

    def listen(self, on_command: Callable[[Command], None]) -> None:
        """In the running Windar: call `on_command` with what other launches ask for."""

        def run() -> None:
            while True:
                if win32event.WaitForSingleObject(self._open, win32event.INFINITE) != win32con.WAIT_OBJECT_0:
                    return
                try:
                    for command in self._mailbox.take():
                        on_command(command)
                except Exception:
                    log.exception("Could not do what another launch asked for")

        threading.Thread(target=run, name="windar-instance", daemon=True).start()
