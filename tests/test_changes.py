"""Whole changes against in-memory services: series, guests, undo, and changes made offline."""

from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from fake_services import GoogleServer, Raw, TodoistServer
from wincal.cache import Cache
from wincal.config import AppConfig
from wincal.models import Event, NewEvent, NewTask, Repeat, Snapshot, Task
from wincal.services.errors import Conflict, ServiceError, ServiceUnavailable
from wincal.services.google_auth import GoogleAuth
from wincal.services.google_calendar import GoogleCalendarClient
from wincal.services.secrets import GOOGLE_REFRESH_TOKEN, TODOIST_TOKEN, MemoryStore
from wincal.services.todoist import TodoistClient
from wincal.store import DurationStore
from wincal.sync import SyncService

START, END = date(2026, 12, 1), date(2027, 2, 1)
ZONE = "Europe/Vienna"


class World:
    def __init__(self, tmp_path: Path) -> None:
        secret = tmp_path / "client_secret.json"
        secret.write_text('{"installed": {"client_id": "i", "client_secret": "s"}}')
        self.path = tmp_path / "cache.sqlite3"
        self.secrets = MemoryStore({TODOIST_TOKEN: "tok", GOOGLE_REFRESH_TOKEN: "r"})
        self.auth = GoogleAuth(secret, self.secrets)
        self.google, self.todoist = GoogleServer(), TodoistServer()
        self.now = datetime(2026, 12, 7, 8, tzinfo=UTC)
        self.start()

    def start(self) -> None:
        """Start the app (again): only what is on disk stays."""
        self.cache = Cache(self.path)
        self.sync = SyncService(
            AppConfig(refresh_minutes=5),
            self.cache,
            self.secrets,
            self.auth,
            google_factory=lambda _auth: GoogleCalendarClient(lambda: "t", self.google.client()),
            todoist_factory=lambda token: TodoistClient(
                token, self.todoist.client(), DurationStore(self.path.with_name("durations.json"))
            ),
            clock=lambda: self.now,
        )

    @property
    def offline(self) -> bool:
        return self.google.offline

    @offline.setter
    def offline(self, value: bool) -> None:
        self.google.offline = self.todoist.offline = value

    def load(self) -> Snapshot:
        return self.sync.load(START, END)

    def event(self, title: str, day: int | None = None) -> Event:
        found = [e for e in self.load().events if e.title == title and day in (None, _day(e))]
        assert found, f"no {title} on {day}"
        return found[0]

    def days(self, title: str) -> list[int]:
        """The days of December with an event of this title."""
        found = [e for e in self.load().events if e.title == title]
        return sorted(_day(e) for e in found if _start(e).month == 12)

    def task(self, content: str) -> Task:
        snapshot = self.load()
        return next(t for t in [*snapshot.tasks, *snapshot.undated] if t.content == content)

    def raw(self, title: str) -> Raw:
        events = [e for c in self.google.calendars.values() for e in c.values()]
        return next(e for e in events if e.get("summary") == title and e["status"] != "cancelled")


def _start(event: Event) -> datetime:
    assert isinstance(event.start, datetime)
    return event.start.astimezone(ZoneInfo(ZONE))


def _day(event: Event) -> int:
    return _start(event).day


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(tmp_path)


def new_event(title: str = "Gym", day: int = 8, hour: int = 10, **more: Any) -> NewEvent:
    start = f"2026-12-{day:02}T{hour:02}:00:00"
    end = f"2026-12-{day:02}T{hour + 1:02}:00:00"
    form = {"calendar_id": "c", "title": title, "time_zone": ZONE, "start": start, "end": end}
    return NewEvent.model_validate({**form, "all_day": False, **more})


def edit(event: Event, *, by: timedelta = timedelta(0), **change: Any) -> NewEvent:
    """The form opened on `event`, with some fields changed and moved in time."""
    form = {
        "calendar_id": event.calendar_id,
        "title": event.title,
        "location": event.location,
        "time_zone": ZONE,
        "start": event.start + by,
        "end": event.end + by,
        "all_day": event.all_day,
        "notes": event.description,
    }
    return NewEvent.model_validate({**form, **change})


# ---- series ------------------------------------------------------------------------------------


def weekly(world: World, **repeat: Any) -> None:
    world.sync.create_event(new_event(recurrence=Repeat(freq="weekly", **repeat)))


def test_a_series_on_chosen_days_starts_on_one_of_them(world: World) -> None:
    weekly(world, days=["MO", "TH"], until=date(2026, 12, 21))  # made on a Tuesday
    assert world.days("Gym") == [10, 14, 17, 21]
    info = world.sync.event_series(world.event("Gym").id)
    assert info.repeat == Repeat(freq="weekly", days=["MO", "TH"], until=date(2026, 12, 21))


def test_changing_one_occurrence(world: World) -> None:
    weekly(world)
    opened = world.event("Gym", 15)
    world.sync.update_event(opened, edit(opened, title="Yoga"))
    assert (world.days("Gym"), world.days("Yoga")) == ([8, 22, 29], [15])
    world.sync.undo()
    assert world.days("Gym") == [8, 15, 22, 29]


def test_changing_this_and_following(world: World) -> None:
    weekly(world, count=5)
    opened = world.event("Gym", 22)
    world.sync.update_event(opened, edit(opened, title="Yoga", by=timedelta(days=1, hours=2)), "following")
    assert (world.days("Gym"), world.days("Yoga")) == ([8, 15], [23, 30])
    assert _start(world.event("Yoga")).hour == 12
    yoga = [e for e in world.load().events if e.title == "Yoga"]
    assert len(yoga) == 3  # five in all, as before
    world.sync.undo()
    assert (world.days("Gym"), world.days("Yoga")) == ([8, 15, 22, 29], [])
    world.sync.redo()
    assert (world.days("Gym"), world.days("Yoga")) == ([8, 15], [23, 30])


def test_changing_a_whole_series(world: World) -> None:
    weekly(world, days=["TU", "FR"])
    opened = world.event("Gym", 15)
    world.sync.update_event(opened, edit(opened, by=timedelta(days=1)), "all")
    assert world.days("Gym") == [9, 11, 16, 18, 23, 25, 30]  # Tuesdays became Wednesdays
    opened = world.event("Gym", 16)
    world.sync.update_event(opened, edit(opened, recurrence=Repeat(freq="weekly", interval=2)), "all")
    assert world.days("Gym") == [9, 23]
    opened = world.event("Gym", 23)
    world.sync.update_event(opened, edit(opened, recurrence=None), "all")
    assert world.days("Gym") == [9]
    for _ in range(3):
        world.sync.undo()
    assert world.days("Gym") == [8, 11, 15, 18, 22, 25, 29]


def test_an_all_day_series(world: World) -> None:
    world.sync.create_event(
        NewEvent(
            calendar_id="c",
            title="Rent",
            start=date(2026, 12, 8),
            end=date(2026, 12, 9),
            all_day=True,
            recurrence=Repeat(freq="weekly"),
        )
    )
    opened = next(e for e in world.load().events if e.start == date(2026, 12, 22))
    new = edit(opened, by=timedelta(days=2))
    world.sync.update_event(opened, new, "following")
    days = [e.start.isoformat() for e in world.load().events][:4]
    assert sorted(days) == ["2026-12-08", "2026-12-15", "2026-12-24", "2026-12-31"]


@pytest.mark.parametrize(("scope", "left"), [("one", [8, 22, 29]), ("following", [8]), ("all", [])])
def test_deleting_from_a_series_and_undoing(world: World, scope: Any, left: list[int]) -> None:
    weekly(world)
    world.sync.delete_event(world.event("Gym", 15).id, scope=scope)
    assert world.days("Gym") == left
    assert world.sync.undo() == "Delete “Gym”"
    assert world.days("Gym") == [8, 15, 22, 29]


# ---- guests and meetings -----------------------------------------------------------------------


def test_guests_are_added_told_and_removed(world: World) -> None:
    event = world.sync.create_event(new_event(guests=["ann@x.at", "bob@x.at"], meet=True))
    assert event.meeting_link == "https://meet.google.com/abc-defg-hij"
    assert [m for m, _ in world.google.emails] == ["POST"]
    raw = world.raw("Gym")
    raw["attendees"][0]["responseStatus"] = "accepted"
    opened = world.sync.load(START, END, force=True).events[0]
    changed = edit(opened, guests=["ann@x.at", "eve@x.at"], meet=False, notify_guests=False)
    event = world.sync.update_event(opened, changed)
    assert [(a.email, a.response_status) for a in event.attendees] == [
        ("ann@x.at", "accepted"),
        ("eve@x.at", "needsAction"),
    ]
    assert event.meeting_link is None
    assert len(world.google.emails) == 1  # the user chose not to tell them


def test_answering_an_invitation(world: World) -> None:
    world.sync.create_event(new_event())
    raw = world.raw("Gym")
    raw["organizer"] = {"email": "boss@x.at"}
    raw["attendees"] = [
        {"email": "boss@x.at", "organizer": True, "responseStatus": "accepted"},
        {"email": "me@x.at", "self": True, "responseStatus": "needsAction"},
    ]
    opened = world.sync.load(START, END, force=True).events[0]
    assert (opened.response_status, opened.can_modify) == ("needsAction", False)
    world.sync.answer_event(opened.id, "tentative")
    assert world.event("Gym").response_status == "tentative"
    assert world.google.emails[-1][0] == "PATCH"  # the organizer is told
    world.sync.answer_event(opened.id, "declined")
    assert world.load().events == []
    world.sync.undo()
    assert world.event("Gym").response_status == "tentative"


# ---- undo --------------------------------------------------------------------------------------


def test_undo_and_redo_events(world: World) -> None:
    opened = world.sync.create_event(new_event())
    world.sync.update_event(opened, edit(opened, calendar_id="d", title="Swim", by=timedelta(hours=1)))
    assert world.event("Swim").calendar_id == "d"
    status = world.load().status
    assert (status.undo, status.redo) == ("Change “Gym”", None)
    world.sync.undo()
    back = world.event("Gym")
    assert (back.calendar_id, _start(back).hour) == ("c", 10)
    world.sync.undo()
    assert world.load().events == []
    assert world.sync.undo() is None
    world.sync.redo()
    world.sync.redo()
    assert world.event("Swim").calendar_id == "d"
    assert world.load().status.redo is None


def test_undo_refuses_to_overwrite_a_later_change(world: World) -> None:
    opened = world.sync.create_event(new_event())
    world.sync.update_event(opened, edit(opened, title="Swim"))
    world.raw("Swim")["summary"] = "Theirs"
    with pytest.raises(Conflict, match="cannot be undone"):
        world.sync.undo()
    assert world.raw("Theirs")
    assert world.load().status.undo == "Add “Gym”"


def test_undo_tasks(world: World) -> None:
    world.sync.create_task(NewTask(content="Read", due=date(2026, 12, 9), labels=["uni"]))
    opened = world.task("Read")
    world.sync.update_task(opened, NewTask(content="Read", due=None, labels=[], project_id="p2"))
    changed = world.task("Read")
    assert (changed.due, changed.labels, changed.project_id) == (None, [], "p2")
    world.sync.undo()
    back = world.task("Read")
    assert (back.due, back.labels, back.project_id) == (date(2026, 12, 9), ["uni"], "inbox")
    world.sync.set_task_completed(back.id, True)
    world.sync.undo()
    assert not world.task("Read").completed


def test_undoing_a_deleted_task_brings_its_subtasks_back(world: World) -> None:
    parent = world.sync.create_task(NewTask(content="Trip", due=date(2026, 12, 9)))
    child = world.sync.create_task(NewTask(content="Tickets", parent_id=parent.id))
    world.sync.create_task(NewTask(content="Seats", parent_id=child.id))
    world.sync.delete_task(parent.id)
    assert world.todoist.tasks == {}
    world.sync.undo()
    trip, tickets, seats = (world.task(c) for c in ("Trip", "Tickets", "Seats"))
    assert (tickets.parent_id, seats.parent_id) == (trip.id, tickets.id)
    for _ in range(3):
        world.sync.undo()  # these were about the old ids
    assert world.todoist.tasks == {}


def test_undoing_a_completed_repeating_task_goes_back_a_date(world: World) -> None:
    form = {"content": "Bins", "due": "2026-12-08", "due_time": "18:30", "repeat": "every tuesday"}
    world.sync.create_task(NewTask.model_validate(form))
    opened = world.task("Bins")
    assert (opened.recurring, opened.due_string) == (True, "every tuesday")
    assert world.todoist.tasks["t1"]["due"]["string"] == "every tuesday at 18:30"
    world.sync.set_task_completed(opened.id, True)
    assert world.sync.load(START, END, force=True).tasks[0].due == date(2026, 12, 15)
    world.sync.undo()
    assert world.task("Bins").due == date(2026, 12, 8)


# ---- offline -----------------------------------------------------------------------------------


def test_changes_made_offline_are_sent_in_order(world: World) -> None:
    kept = world.sync.create_event(new_event("Kept"))
    gone = world.sync.create_event(new_event("Gone"))
    world.load()
    world.offline = True
    made = world.sync.create_event(new_event("New", 9))
    assert made.pending
    world.sync.update_event(made, edit(made, title="Newer"))
    world.sync.update_event(kept, edit(kept, title="Kept 2"))
    world.sync.delete_event(gone.id)
    task = world.sync.create_task(NewTask(content="Buy", due=date(2026, 12, 9)))
    world.sync.create_task(NewTask(content="Milk", parent_id=task.id))
    world.sync.update_task(task, NewTask(content="Buy food", due=date(2026, 12, 10)))
    world.sync.set_task_completed(task.id, True)

    snapshot = world.load()
    assert sorted(e.title for e in snapshot.events) == ["Kept 2", "Newer"]
    assert [(t.content, t.completed) for t in snapshot.tasks] == [("Buy food", True)]
    assert snapshot.status.pending == 7  # the new event and its change are one
    world.start()  # nothing is lost by closing the app
    assert sorted(e.title for e in world.load().events) == ["Kept 2", "Newer"]

    world.offline = False
    snapshot = world.sync.load(START, END, force=True)
    assert (snapshot.status.pending, snapshot.status.problems) == (0, [])
    assert sorted(e.title for e in snapshot.events) == ["Kept 2", "Newer"]
    assert not any(e.pending for e in snapshot.events)
    buy, milk = world.todoist.tasks["t1"], world.todoist.tasks["t2"]
    assert (buy["content"], buy["checked"], milk["parent_id"]) == ("Buy food", True, "t1")


def test_a_lost_answer_does_not_add_twice(world: World) -> None:
    world.load()
    world.google.lose_answers = world.todoist.lose_answers = 1
    world.sync.create_event(new_event())
    world.sync.create_task(NewTask(content="Read", due=date(2026, 12, 9)))
    assert world.load().status.pending == 2
    snapshot = world.sync.load(START, END, force=True)
    assert (snapshot.status.pending, snapshot.status.problems) == (0, [])
    assert [e.title for e in snapshot.events] == ["Gym"]
    assert [t.content for t in snapshot.tasks] == ["Read"]


def test_a_lost_answer_while_splitting_a_series(world: World) -> None:
    weekly(world)
    opened = world.event("Gym", 22)
    world.google.lose_answers = 1
    world.sync.update_event(opened, edit(opened, title="Yoga"), "following")
    assert (world.days("Gym"), world.days("Yoga")) == ([8, 15], [22, 29])  # shown before it is sent
    world.sync.load(START, END, force=True)
    assert (world.days("Gym"), world.days("Yoga")) == ([8, 15], [22, 29])
    assert world.load().status.problems == []


def test_undo_before_sending(world: World) -> None:
    kept = world.sync.create_event(new_event("Kept"))
    world.load()
    world.offline = True
    made = world.sync.create_event(new_event("New", 9))
    world.sync.update_event(made, edit(made, title="Newer"))
    world.sync.delete_event(kept.id)

    def titles() -> list[str]:
        return sorted(e.title for e in world.load().events)

    assert titles() == ["Newer"]
    world.sync.undo()
    assert titles() == ["Kept", "Newer"]
    world.sync.undo()
    assert titles() == ["Kept", "New"]
    world.sync.undo()
    assert titles() == ["Kept"]
    with pytest.raises(ServiceUnavailable, match="No connection"):
        world.sync.undo()  # this one was sent, so taking it back needs Google
    world.sync.redo()
    world.offline = False
    world.sync.load(START, END, force=True)
    assert titles() == ["Kept", "New"]
    world.sync.undo()  # sent meanwhile: now undone at Google
    assert titles() == ["Kept"]


def test_a_new_event_deleted_offline_leaves_nothing(world: World) -> None:
    world.load()
    world.google.lose_answers = 1
    made = world.sync.create_event(new_event(guests=["ann@x.at"]))  # it did get through
    world.offline = True
    world.sync.delete_event(made.id)
    assert world.load().events == []
    world.offline = False
    assert world.sync.load(START, END, force=True).events == []


def test_an_offline_change_that_clashes_is_reported(world: World) -> None:
    opened = world.sync.create_event(new_event())
    world.load()
    world.offline = True
    world.sync.update_event(opened, edit(opened, title="Mine"))
    world.raw("Gym")["summary"] = "Theirs"
    world.offline = False
    snapshot = world.sync.load(START, END, force=True)
    assert [e.title for e in snapshot.events] == ["Theirs"]
    assert len(snapshot.status.problems) == 1
    assert "Change “Gym” was not saved" in snapshot.status.problems[0]
    world.sync.clear_problems()
    assert world.load().status.problems == []


def test_offline_series_changes_wait_one_at_a_time(world: World) -> None:
    weekly(world)
    opened = world.event("Gym", 15)
    world.offline = True
    world.sync.delete_event(opened.id, scope="following")
    assert world.days("Gym") == [8]
    with pytest.raises(ServiceError, match="waiting"):
        world.sync.delete_event(world.event("Gym", 8).id)
    world.offline = False
    world.sync.load(START, END, force=True)
    assert world.days("Gym") == [8]


def test_attachments_need_a_connection(world: World, tmp_path: Path) -> None:
    world.sync.accounts.get("google").drive.upload = _unreachable  # type: ignore[method-assign,union-attr]
    with pytest.raises(ServiceError, match="Attachments need"):
        world.sync.create_event(new_event(), [tmp_path / "a.pdf"])
    assert world.cache.changes() == {}


def _unreachable(path: Path) -> dict[str, Any]:
    raise ServiceUnavailable("offline")


def test_old_queued_toggles_are_kept(world: World) -> None:
    task_id = world.todoist.add(content="Old", due={"date": "2026-12-09"})
    with world.cache._db as db:
        db.execute(
            "CREATE TABLE pending_toggle (task_id TEXT PRIMARY KEY, completed INTEGER, queued_at TEXT)"
        )
        db.execute("INSERT INTO pending_toggle VALUES (?, 1, '')", (task_id,))
    world.start()
    world.load()
    assert world.todoist.tasks[task_id]["checked"]


def test_disconnecting_forgets_what_was_waiting(world: World) -> None:
    world.load()
    world.offline = True
    world.sync.create_task(NewTask(content="Read"))
    world.sync.disconnect_todoist()
    assert world.cache.changes() == {}
    assert world.sync.undo() is None


# ---- tasks and search --------------------------------------------------------------------------


def test_changing_the_time_of_a_repeating_task_keeps_its_rule(world: World) -> None:
    due = {
        "date": "2026-12-08T18:30:00",
        "string": "ogni martedì alle 18:30",
        "lang": "it",
        "is_recurring": True,
    }
    world.todoist.add(content="Bins", due=due)
    opened = world.task("Bins")
    form = {"content": "Bins", "due": "2026-12-08", "due_time": "07:15", "repeat": opened.due_string}
    world.sync.update_task(opened, NewTask.model_validate(form))
    saved = world.todoist.tasks["t1"]["due"]
    assert (saved["date"], saved["string"], saved["lang"]) == (
        "2026-12-08T07:15:00",
        "ogni martedì alle 07:15",
        "it",
    )


def test_tasks_without_a_date_are_listed_apart(world: World) -> None:
    world.todoist.add(content="Someday")
    snapshot = world.load()
    assert (snapshot.tasks, [t.content for t in snapshot.undated]) == ([], ["Someday"])


def test_search_reaches_all_years_and_the_notes(world: World) -> None:
    old = new_event("Dentist", notes="Bring the X-ray").model_copy(
        update={
            "start": datetime(2019, 3, 5, 9, tzinfo=UTC),
            "end": datetime(2019, 3, 5, 10, tzinfo=UTC),
        }
    )
    world.sync.create_event(old)
    world.todoist.add(content="Call", description="ask for the x-ray")
    world.todoist.history.append(
        {"id": "h", "content": "X-ray booked", "completed_at": "2026-02-01T10:00:00Z", "due": None}
    )
    found = world.sync.search("x-ray")
    assert [e.title for e in found.events] == ["Dentist"]
    assert sorted((t.content, t.completed) for t in found.tasks) == [("Call", False), ("X-ray booked", True)]
    assert world.sync.search("  ").events == []
    world.google.offline = True
    assert world.sync.search("x-ray").unavailable == ["Google Calendar"]
