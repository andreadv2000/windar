"""When to notify: event reminders, events starting, Todoist tasks due. Pure logic plus a small record of
what was already sent, so a restart does not repeat a notification.

The Windows side (toasts, buttons) is in desktop/toasts.py.
"""

import json
import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Literal

from .i18n import tr
from .models import Event, Snapshot, Task

log = logging.getLogger(__name__)

NoticeKind = Literal["reminder", "start", "task"]

EN_DASH = "\u2013"
LATE_LIMIT = timedelta(minutes=5)
"""A notice found later than this after its time (PC asleep, widget closed) is skipped, not sent late.
An event's start is the exception: it is still announced while the event runs."""
KEEP_SENT = timedelta(days=3)
"""How long sent notices are remembered. No notice may be sent later than this, or it could repeat."""


@dataclass(frozen=True)
class Notice:
    kind: NoticeKind
    key: str
    """Unique per item and moment: sent once."""
    at: datetime
    title: str
    when: str
    """The item's time, e.g. "9:00 - 10:00 AM" with an en dash."""
    detail: str | None = None
    """Event: calendar name and location; task: project."""
    location: str | None = None
    minutes_before: int = 0
    day: date | None = None
    """The day to show in the agenda for "Open"."""
    task_id: str | None = None
    until: datetime | None = None
    """Worth sending late up to this moment (an event's end); None = only LATE_LIMIT."""

    @property
    def expires(self) -> datetime:
        latest = self.at + LATE_LIMIT
        if self.until is not None:
            latest = max(latest, self.until)
        return min(latest, self.at + KEEP_SENT)


def _local(moment: date | datetime) -> datetime:
    if isinstance(moment, datetime):
        return moment.astimezone()
    return datetime.combine(moment, time()).astimezone()


def _clock(moment: datetime, hour24: bool = False) -> str:
    if hour24:
        return moment.strftime("%H:%M")
    return moment.strftime("%I:%M %p").lstrip("0")


def time_range(event: Event, hour24: bool = False) -> str:
    if event.all_day or not isinstance(event.start, datetime) or not isinstance(event.end, datetime):
        return tr("All day")
    return f"{_clock(event.start.astimezone(), hour24)} {EN_DASH} {_clock(event.end.astimezone(), hour24)}"


def notices(
    snapshot: Snapshot,
    projects: dict[str, str] | None = None,
    default_alert: int = 0,
    *,
    hour24: bool = False,
) -> list[Notice]:
    """Every notice the snapshot's items ask for, at any time.

    `default_alert`: minutes before the start for timed events whose calendar has no reminders; 0 = none.
    """
    found: list[Notice] = []
    for event in snapshot.events:
        found.extend(_event_notices(event, default_alert, hour24))
    for task in snapshot.tasks:
        found.extend(_task_notice(task, projects or {}, hour24))
    return found


def _alerts(event: Event, default_alert: int) -> list[int]:
    """Minutes before the start. An event set to have no alert (its own, empty reminders) stays silent."""
    if event.reminders or event.own_reminders or event.all_day:
        return event.reminders
    return [default_alert]


def _event_notices(event: Event, default_alert: int, hour24: bool) -> list[Notice]:
    start = _local(event.start)

    def notice(kind: NoticeKind, key: str, at: datetime, minutes: int = 0) -> Notice:
        return Notice(
            kind=kind,
            key=key,
            at=at,
            title=event.title,
            when=time_range(event, hour24),
            detail=event.calendar_name,
            location=event.location,
            minutes_before=minutes,
            day=start.date(),
        )

    found = [
        notice("reminder", f"reminder:{event.id}:{start.isoformat()}:{m}", start - timedelta(minutes=m), m)
        for m in _alerts(event, default_alert)
        if m > 0  # "at the start" is the start notice
    ]
    if not event.all_day:
        started = notice("start", f"start:{event.id}:{start.isoformat()}", start)
        found.append(replace(started, until=_local(event.end)))
    return found


def _task_notice(task: Task, projects: dict[str, str], hour24: bool) -> list[Notice]:
    if task.completed or task.due_time is None:
        return []  # only tasks with a time
    due = task.due_time.astimezone()
    return [
        Notice(
            kind="task",
            key=f"task:{task.id}:{due.isoformat()}",
            at=due,
            title=task.content,
            when=_clock(due, hour24),
            detail=projects.get(task.project_id or "", task.project_id),
            day=due.date(),
            task_id=task.id,
        )
    ]


def due_now(all_notices: list[Notice], now: datetime, sent: set[str]) -> list[Notice]:
    """The notices whose time has come, not yet sent and not too late, earliest first."""
    ready = [n for n in all_notices if n.at <= now < n.expires and n.key not in sent]
    return sorted(ready, key=lambda n: n.at)


def lead_time(minutes: int) -> str:
    """'In 10 minutes', 'In 1 hour', 'In 2 days'."""
    if minutes % 1440 == 0:
        n, unit = minutes // 1440, "day"
    elif minutes % 60 == 0:
        n, unit = minutes // 60, "hour"
    else:
        n, unit = minutes, "minute"
    return tr(f"In 1 {unit}") if n == 1 else tr(f"In {{n}} {unit}s", n=n)


class SentLog:
    """The keys of notices already sent, with when; old ones are dropped. Thread-safe."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._lock = threading.Lock()
        self._sent = self._read()

    def _read(self) -> dict[str, str]:
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        except (OSError, ValueError):
            log.warning("Ignoring unreadable %s", self._path, exc_info=True)
            return {}
        return {str(k): str(v) for k, v in data.items()} if isinstance(data, dict) else {}

    def keys(self) -> set[str]:
        with self._lock:
            return set(self._sent)

    def add(self, key: str, now: datetime) -> None:
        with self._lock:
            self._sent[key] = now.isoformat()
            oldest = now - KEEP_SENT
            self._sent = {k: v for k, v in self._sent.items() if _is_recent(v, oldest)}
            tmp = self._path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._sent, indent=1), encoding="utf-8")
            tmp.replace(self._path)


def _is_recent(value: str, oldest: datetime) -> bool:
    try:
        return datetime.fromisoformat(value) >= oldest
    except (ValueError, TypeError):
        return False


class NotificationService:
    """Checks every CHECK_EVERY seconds which notices are due and shows them. Runs on its own thread."""

    CHECK_EVERY = 20.0
    MAX_TRIES = 3
    """How often a notice that Windows refuses is tried, one check apart, while it is not too late."""

    def __init__(
        self,
        snapshot: Callable[[], Snapshot | None],
        projects: Callable[[], dict[str, str]],
        show: Callable[[Notice], None],
        sent: SentLog,
        clock: Callable[[], datetime] = lambda: datetime.now().astimezone(),
        *,
        default_alert: int = 0,
        hour24: bool = False,
    ) -> None:
        self._snapshot = snapshot
        self._projects = projects
        self._show = show
        self._sent = sent
        self._clock = clock
        self._hour24 = hour24
        self._default_alert = default_alert
        self._failed: dict[str, int] = {}
        """Notices to try again, with the tries so far. Not kept over a restart."""
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="wincal-notifications", daemon=True)

    def configure(self, *, default_alert: int, hour24: bool) -> None:
        """The settings changed."""
        self._default_alert, self._hour24 = default_alert, hour24

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                self.check()
            except Exception:
                log.exception("Notification check failed")
            self._stop.wait(self.CHECK_EVERY)

    def check(self) -> list[Notice]:
        """Show the notices due now. Returns them (for tests)."""
        snapshot = self._snapshot()
        if snapshot is None:
            return []
        now = self._clock()
        found = notices(snapshot, default_alert=self._default_alert, hour24=self._hour24)
        due = due_now(found, now, self._sent.keys() - self._failed.keys())
        if any(n.kind == "task" for n in due):
            names = self._project_names()
            due = [replace(n, detail=names.get(n.detail or "")) if n.kind == "task" else n for n in due]
        for notice in due:
            self._sent.add(notice.key, now)  # first: if this fails, the toast would come back every 20 s
            tries = self._failed.pop(notice.key, 0) + 1
            try:
                self._show(notice)
            except Exception:
                log.exception(
                    "Could not show notification %s (try %d of %d)", notice.key, tries, self.MAX_TRIES
                )
                if tries < self.MAX_TRIES:
                    self._failed[notice.key] = tries
        return due

    def _project_names(self) -> dict[str, str]:
        try:
            return self._projects()
        except Exception:
            log.warning("Todoist project names unavailable", exc_info=True)
            return {}
