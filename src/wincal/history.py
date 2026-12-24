"""What Ctrl+Z and Ctrl+Y take back and do again. Kept while the app runs."""

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Any

from .changes import Change, Service
from .services.steps import Step, Steps

MAX_ENTRIES = 50


@dataclass(frozen=True)
class Entry:
    """One change: either sent, with the steps that take it back, or still in the queue."""

    label: str
    service: Service
    steps: Steps = field(default_factory=list)
    queued: int | None = None
    """Its place in the queue."""
    previous: Change | None = None
    """What was in that place before (None: nothing)."""
    sent_from: int | None = None
    """The place it had in the queue, once sent."""
    log: list[dict[str, Any]] = field(default_factory=list)
    """What an earlier try to take it back did (see services/journal.py)."""


class History:
    """Not thread-safe: SyncService guards it with its write lock."""

    def __init__(self) -> None:
        self.undo: list[Entry] = []
        self.redo: list[Entry] = []

    def add(self, entry: Entry) -> None:
        """Remember a new change; what was undone before can no longer be done again."""
        self.undo = [*self.undo, entry][-MAX_ENTRIES:]
        self.redo = []

    def last(self, *, redo: bool) -> Entry | None:
        entries = self.redo if redo else self.undo
        return entries[-1] if entries else None

    def replace_last(self, reverse: Entry | None, *, redo: bool) -> None:
        """The last change was taken back (or, with `redo`, made again): `reverse` does the opposite."""
        source, target = (self.redo, self.undo) if redo else (self.undo, self.redo)
        source, target = source[:-1], [*target, reverse] if reverse else target
        self.undo, self.redo = (target, source) if redo else (source, target)

    def interrupted(self, log: list[dict[str, Any]], *, redo: bool) -> None:
        """Taking the last change back got only as far as `log`: the next try goes on from there."""
        entries = self.redo if redo else self.undo
        entries = [*entries[:-1], replace(entries[-1], log=log)]
        self.undo, self.redo = (self.undo, entries) if redo else (entries, self.redo)

    def _each(self, change: Callable[[list[Entry]], list[Entry]]) -> None:
        self.undo, self.redo = change(self.undo), change(self.redo)

    def sent(self, queued: int, steps: Steps) -> None:
        """The queued change was sent: from now on `steps` take it back. Several changes of an item
        still in the queue were sent as one, and are taken back as one."""
        first = next((e for e in self.undo if e.queued == queued), None)

        def settle(entry: Entry) -> list[Entry]:
            if entry.queued != queued:
                return [entry]
            if entry is not first or not steps:
                return []
            return [replace(entry, queued=None, sent_from=queued, previous=None, steps=steps)]

        self._each(lambda entries: [settled for e in entries for settled in settle(e)])

    def forget(self, service: Service) -> None:
        self._each(lambda entries: [e for e in entries if e.service != service])

    def rename(self, ids: dict[str, str]) -> None:
        """Tasks and events that were made again have new ids."""

        def step(s: Step) -> Step:
            event = ids.get(f"{s.calendar_id}:{s.item_id}") if s.calendar_id else None
            if event:  # its steps name the event without its calendar
                return replace(s, item_id=event.rpartition(":")[2])
            parent = s.body.get("parent_id")
            body = {**s.body, "parent_id": ids[parent]} if parent in ids else s.body
            return replace(s, item_id=ids.get(s.item_id, s.item_id), body=body)

        if ids:
            self._each(lambda entries: [replace(e, steps=[step(s) for s in e.steps]) for e in entries])
