"""What a change has done so far, so that trying again after a lost answer goes on from there.

A change can take several reads and writes. While its journal is active, each one is noted with its
answer. Trying again runs the same code, but everything noted is answered from the journal: only the
write whose answer was lost is looked up in the service, and only what is left is done."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

from . import errors
from .errors import AuthRequired, NotSent, ServiceError, ServiceUnavailable

type Json = Any
_active: ContextVar["Journal | None"] = ContextVar("journal", default=None)


class Journal:
    def __init__(
        self, log: list[dict[str, Json]] | None = None, save: Callable[[list[dict[str, Json]]], object] = len
    ) -> None:
        self._log = [*(log or [])]
        self._next = 0
        self._save = save  # called before each write, in case the app is closed during it

    @contextmanager
    def active(self) -> Iterator[None]:
        self._next = 0
        token = _active.set(self)
        try:
            yield
        finally:
            _active.reset(token)

    def kept(self) -> list[dict[str, Json]]:
        """What the next try must know: nothing, if no write can have arrived. Reads after the last
        write are left out, to be done afresh."""
        last = max((n for n, entry in enumerate(self._log) if "plan" in entry), default=-1)
        return self._log[: last + 1]

    def read(self, fetch: Callable[[], Json]) -> Json:
        if self._next == len(self._log):
            self._log.append({"answer": fetch()})
        entry = self._log[self._next]
        self._next += 1
        return entry["answer"]

    def write(self, plan: Json, send: Callable[[Json], Json], settle: Callable[[Json], Json]) -> Json:
        again = self._next < len(self._log)
        if not again:
            self._log.append({"plan": plan})
            self._save(self._log)
        entry = self._log[self._next]
        if "answer" not in entry and "refused" not in entry:
            try:
                entry["answer"] = (settle if again else send)(entry["plan"])
            except (NotSent, AuthRequired):
                if not again:
                    self._log.pop()
                raise
            except ServiceUnavailable:
                raise
            except ServiceError as exc:
                entry["refused"] = [type(exc).__name__, str(exc)]
        self._next += 1
        if "refused" in entry:
            kind, text = entry["refused"]
            raise getattr(errors, kind)(text)
        return entry["answer"]


def read(fetch: Callable[[], Json]) -> Json:
    """`fetch()`, or what it answered in an earlier try."""
    journal = _active.get()
    return journal.read(fetch) if journal else fetch()


def write(plan: Json, send: Callable[[Json], Json], settle: Callable[[Json], Json] | None = None) -> Json:
    """`send(plan)`. If an earlier try got no answer, `settle(plan)`: find out whether it got through, and
    send it only if not. Without `settle`, sending twice does no harm. `plan` is the one of the first try."""
    journal = _active.get()
    return journal.write(plan, send, settle or send) if journal else send(plan)
