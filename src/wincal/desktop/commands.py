"""What Windar can be asked to do when it is started: from the taskbar's jump list, by opening an .ics file,
or with its global shortcuts."""

import argparse
import json
import logging
import os
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal, get_args

log = logging.getLogger(__name__)

Action = Literal["open", "new-event", "new-task", "today", "search", "import"]
FLAGS: tuple[Action, ...] = ("new-event", "new-task", "today")
"""Each is also a command-line option."""


@dataclass(frozen=True)
class Command:
    action: Action = "open"
    path: str | None = None
    """The .ics file to import."""


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("file", nargs="?", help="an .ics file to import into a calendar")
    group = parser.add_mutually_exclusive_group()
    for flag in FLAGS:
        group.add_argument(f"--{flag}", dest="action", action="store_const", const=flag)


def from_arguments(args: argparse.Namespace) -> Command:
    if args.file:
        # Absolute: the Windar that opens it runs in another folder.
        return Command("import", str(Path(args.file).absolute()))
    return Command(args.action or "open")


def named(name: str) -> Command:
    """The command of a global shortcut."""
    for action in get_args(Action):
        if action == name:
            return Command(action)
    raise ValueError(f"Unknown command {name!r}")


class Mailbox:
    """Commands on their way from a second launch to the running Windar: one small file each."""

    def __init__(self, folder: Path) -> None:
        self._folder = folder

    def put(self, command: Command) -> None:
        self._folder.mkdir(parents=True, exist_ok=True)
        path = self._folder / f"{uuid.uuid4().hex}.json"
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(command)), encoding="utf-8")
        os.replace(tmp, path)  # noqa: PTH105

    def take(self) -> list[Command]:
        """The waiting commands, oldest first; they are gone afterwards."""
        found = []
        for path in sorted(self._folder.glob("*.json"), key=lambda p: p.stat().st_mtime_ns):
            try:
                command = _read(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                log.warning("Ignoring an unreadable command", exc_info=True)
                command = None
            path.unlink(missing_ok=True)
            if command:
                found.append(command)
        return found


def _read(text: str) -> Command | None:
    data = json.loads(text)
    action, path = data.get("action"), data.get("path")
    if action not in get_args(Action) or not (path is None or isinstance(path, str)):
        return None
    return Command(action, path)
