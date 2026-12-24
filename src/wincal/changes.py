"""The user's changes as data: one can be sent now, or wait in the queue while offline. Until it is
sent, the calendar shows what it will look like."""

from collections.abc import Callable, Iterable
from datetime import date, datetime, timedelta
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from .account_ids import account_id_of
from .models import Answer, Attendee, Calendar, Event, NewEvent, NewTask, Scope, Snapshot, Task

Service = str
"""Whose queue a change is in: "todoist", or the id of a calendar account ("google", "microsoft-1")."""
TEMP_PREFIX = "new-"
"""Starts the id of a task added offline, until Todoist gives it a real one."""


class Change(BaseModel):
    model_config = ConfigDict(frozen=True)

    kind: Literal[
        "create_event",
        "update_event",
        "delete_event",
        "answer_event",
        "create_task",
        "update_task",
        "delete_task",
        "complete_task",
    ]
    key: str
    """The same for every try, so that a new item is not added twice."""
    item_id: str
    label: str = ""
    """In the user's words: 'Delete "Gym"'."""
    event: Event | None = None
    """The event before the change."""
    new_event: NewEvent | None = None
    task: Task | None = None
    """The task before the change."""
    new_task: NewTask | None = None
    scope: Scope = "one"
    answer: Answer | None = None
    notify: bool = False
    completed: bool = False
    log: list[dict[str, Any]] = []
    """What an earlier try did (see services/journal.py). Empty: nothing can have arrived."""

    @property
    def service(self) -> Service:
        return account_id_of(self.item_id) if self.kind.endswith("_event") else "todoist"

    def to_json(self) -> str:
        # Fields left out of a form mean "as it was", so what was not set must stay not set.
        return self.model_dump_json(exclude_unset=True)

    def renamed(self, old: str, new: str) -> "Change":
        """The same change after the item `old` got the id `new`: a task made in Todoist, or an event
        moved to another calendar."""
        update: dict[str, object] = {"item_id": new} if self.item_id == old else {}
        if self.event and self.event.id == old:
            calendar_id = new.rpartition(":")[0]
            update["event"] = self.event.model_copy(update={"id": new, "calendar_id": calendar_id})
            if self.new_event and self.new_event.calendar_id == self.event.calendar_id:
                update["new_event"] = self.new_event.model_copy(update={"calendar_id": calendar_id})
        if self.task and self.task.id == old:
            update["task"] = self.task.model_copy(update={"id": new})
        if self.new_task and self.new_task.parent_id == old:
            update["new_task"] = self.new_task.model_copy(update={"parent_id": new})
        return self.model_copy(update=update) if update else self


def merge(
    snapshot: Snapshot,
    *,
    completed: dict[str, bool] | None = None,
    events: Iterable[Event] = (),
    tasks: Iterable[Task] = (),
    removed: Iterable[str] = (),
) -> Snapshot:
    """The snapshot with these task states applied, the `removed` items dropped, and these events and
    tasks added (or replacing the listed ones with the same id)."""
    states, gone = completed or {}, set(removed)
    fresh_events = {e.id: e for e in events}
    fresh_tasks = {t.id: t for t in tasks}
    if not (states or gone or fresh_events or fresh_tasks):
        return snapshot
    all_events = [
        *(fresh_events.pop(e.id, e) for e in snapshot.events if e.id not in gone),
        *fresh_events.values(),
    ]
    listed = [
        *(fresh_tasks.pop(t.id, t) for t in [*snapshot.tasks, *snapshot.undated] if t.id not in gone),
        *fresh_tasks.values(),
    ]
    all_tasks = [t.model_copy(update={"completed": states[t.id]}) if t.id in states else t for t in listed]
    return snapshot.model_copy(
        update={
            "events": all_events,
            "tasks": [t for t in all_tasks if t.due],
            "undated": [t for t in all_tasks if not t.due],
        }
    )


def preview(snapshot: Snapshot, change: Change) -> Snapshot:  # noqa: PLR0911 (one per kind)
    """The snapshot as it will be once `change` is sent."""
    calendars = {c.id: c for c in snapshot.calendars}
    if change.kind == "create_event" and change.new_event:
        calendar = calendars.get(change.new_event.calendar_id)
        return merge(snapshot, events=[event_preview(change.new_event, change.item_id, calendar)])
    if change.kind == "update_event" and change.event and change.new_event:
        return _update_preview(snapshot, change.event, change.new_event, change.scope, calendars)
    if change.kind == "delete_event":
        return merge(snapshot, removed=[change.item_id, *_same_series(snapshot, change)])
    if change.kind == "answer_event":
        return _answer_preview(snapshot, change)
    if change.kind == "create_task" and change.new_task:
        return merge(snapshot, tasks=[task_preview(change.new_task, change.item_id)])
    if change.kind == "update_task" and change.new_task:
        return merge(snapshot, tasks=[task_preview(change.new_task, change.item_id, change.task)])
    if change.kind == "delete_task":
        return merge(snapshot, removed=_with_subtasks(snapshot, change.item_id))
    if change.kind == "complete_task":
        return merge(snapshot, completed={change.item_id: change.completed})
    return snapshot


def _with_subtasks(snapshot: Snapshot, task_id: str) -> set[str]:
    found = {task_id}
    every = [*snapshot.tasks, *snapshot.undated]
    while more := {t.id for t in every if t.parent_id in found} - found:
        found |= more
    return found


def _same_series(snapshot: Snapshot, change: Change) -> list[str]:
    """The other loaded occurrences a change of a series is for."""
    if change.scope == "one" or change.event is None or change.event.series_id is None:
        return []
    opened = change.event
    return [
        e.id
        for e in snapshot.events
        if e.series_id == opened.series_id
        and e.calendar_id == opened.calendar_id
        and (change.scope == "all" or _day(e.start) >= _day(opened.start))
    ]


def _day(value: date | datetime) -> date:
    return value.astimezone().date() if isinstance(value, datetime) else value


def _update_preview(
    snapshot: Snapshot, opened: Event, new: NewEvent, scope: Scope, calendars: dict[str, Calendar]
) -> Snapshot:
    calendar = calendars.get(new.calendar_id)
    changed = event_preview(new, opened.id, calendar, opened)
    update = Change(kind="update_event", key="", item_id=opened.id, event=opened, scope=scope)
    others = set(_same_series(snapshot, update)) - {opened.id}
    same_kind = opened.all_day == new.all_day
    start_by = _difference(new.start, opened.start) if same_kind else timedelta(0)
    end_by = _difference(new.end, opened.end) if same_kind else timedelta(0)
    moved = [
        changed.model_copy(
            update={"id": e.id, "start": e.start + start_by, "end": e.end + end_by, "all_day": e.all_day}
        )
        for e in snapshot.events
        if e.id in others
    ]
    return merge(snapshot, events=[changed, *moved])


def _difference(new: date | datetime, old: date | datetime) -> timedelta:
    if isinstance(new, datetime) and isinstance(old, datetime):
        return new - old
    return _day(new) - _day(old)


def _answer_preview(snapshot: Snapshot, change: Change) -> Snapshot:
    ids = {change.item_id, *_same_series(snapshot, change)}
    if change.answer == "declined":
        return merge(snapshot, removed=ids)

    def answered(event: Event) -> Event:
        guests = [
            a.model_copy(update={"response_status": change.answer}) if a.me else a for a in event.attendees
        ]
        update = {"response_status": change.answer, "attendees": guests, "pending": True}
        return event.model_copy(update=update)

    return merge(snapshot, events=[answered(e) for e in snapshot.events if e.id in ids])


def event_preview(
    new: NewEvent, event_id: str, calendar: Calendar | None = None, before: Event | None = None
) -> Event:
    """The event a form describes, as the calendar lists it."""
    guests = list(before.attendees) if before else []
    if new.guests is not None:
        wanted = {g.lower() for g in new.guests}
        known = {(a.email or "").lower() for a in guests}
        guests = [a for a in guests if a.me or a.organizer or (a.email or "").lower() in wanted]
        guests += [Attendee(name=g, email=g) for g in new.guests if g.lower() not in known]
    defaults = calendar.default_reminders if calendar else []
    reminders: dict[object, list[int]] = {"default": defaults, "none": []}
    fields = {
        "calendar_id": new.calendar_id,
        "title": new.title,
        "location": new.location,
        "start": new.start,
        "end": new.end,
        "all_day": new.all_day,
        "description": new.notes,
        "calendar_name": calendar.name if calendar else None,
        "own_reminders": new.alert != "default",
        "reminders": reminders[new.alert] if isinstance(new.alert, str) else [new.alert],
        "attendees": guests,
        "meet": before.meet if new.meet is None and before else bool(new.meet),
        "recurring": (before.recurring if before else False) or new.recurrence is not None or bool(new.rules),
        "color_id": before.color_id if new.color_id is None and before else (new.color_id or None),
        "pending": True,
    }
    if before:
        return before.model_copy(update=fields)
    return Event.model_validate({"id": event_id, **fields})


def task_preview(new: NewTask, task_id: str, before: Task | None = None) -> Task:
    """The task a form describes, as the agenda lists it. What the form left out stays as it was."""
    given = new.model_fields_set
    at = new.due_time
    if before and "due_time" not in given and before.due_time:
        at = before.due_time.astimezone().time()
    repeat = new.repeat if not before or "repeat" in given else before.due_string
    fields: dict[str, object] = {
        "content": new.content,
        "due": new.due,
        "due_time": datetime.combine(new.due, at).astimezone() if new.due and at else None,
        "priority": new.priority,
        "description": new.notes,
        "recurring": bool(new.due and repeat),
        "due_string": repeat if new.due else None,
        "pending": True,
    }
    if new.labels is not None:
        fields["labels"] = new.labels
    if "duration_minutes" in given:
        fields["duration_minutes"] = new.duration_minutes
    if new.project_id and (before is None or new.project_id != before.project_id):
        fields |= {"project_id": new.project_id, "section_id": None}
    if before:
        return before.model_copy(update=fields)
    return Task.model_validate({"id": task_id, "completed": False, "parent_id": new.parent_id, **fields})


def words_filter(query: str) -> Callable[..., bool]:
    """Whether every word of `query` is somewhere in the given texts, case ignored."""
    words = query.casefold().split()

    def matches(*texts: str | None) -> bool:
        text = " ".join(t for t in texts if t).casefold()
        return bool(words) and all(word in text for word in words)

    return matches
