"""Colors, task lengths, templates, busy guests and .ics files."""

from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from test_changes import World, edit, new_event
from wincal.bridge import Api
from wincal.models import Event, EventTemplate, NewTask
from wincal.services.ics_file import read_ics, write_ics
from wincal.store import DurationStore, TemplateStore


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(tmp_path)


def test_an_event_gets_a_color_and_goes_back_to_its_calendars(world: World) -> None:
    made = world.sync.create_event(new_event("Single", color_id="11"))
    assert made.color_id == "11"
    raw = next(iter(world.google.calendars["c"].values()))
    assert raw["colorId"] == "11"
    renamed = world.sync.update_event(made, edit(made, title="Other"))
    assert (renamed.title, renamed.color_id) == ("Other", "11")  # a form that says nothing of it
    plain = world.sync.update_event(renamed, edit(renamed, color_id=""))
    assert plain.color_id is None
    world.sync.undo()
    world.now += timedelta(minutes=10)
    world.load()
    assert world.event("Other").color_id == "11"


def timed_task(**more: object) -> NewTask:
    form = {"content": "Write", "due": "2026-12-10", "due_time": "09:00", **more}
    return NewTask.model_validate(form)


@pytest.mark.parametrize("free", [True, False])
def test_a_task_keeps_its_length_with_or_without_todoist(world: World, free: bool) -> None:
    world.todoist.free = free
    made = world.sync.create_task(timed_task(duration_minutes=90))
    assert made.duration_minutes == 90
    raw = world.todoist.tasks[made.id]
    assert raw.get("duration") == (None if free else {"amount": 90, "unit": "minute"})

    changed = world.sync.update_task(made, timed_task(duration_minutes=45))
    assert changed.duration_minutes == 45
    assert world.sync.update_task(changed, timed_task(content="Read")).duration_minutes == 45
    world.sync.undo()
    world.sync.undo()
    world.now += timedelta(minutes=10)
    world.load()
    assert world.task("Write").duration_minutes == 90


def test_lengths_survive_a_restart(tmp_path: Path) -> None:
    store = DurationStore(tmp_path / "d.json")
    store.set("a", 30)
    store.set("b", 60)
    store.set("a", None)
    again = DurationStore(tmp_path / "d.json")
    assert (again.get("a"), again.get("b")) == (None, 60)
    (tmp_path / "d.json").write_text("not json")
    assert DurationStore(tmp_path / "d.json").get("b") is None


def test_templates_are_kept_by_name(tmp_path: Path) -> None:
    store = TemplateStore(tmp_path / "t.json")
    store.save(EventTemplate(name="Lesson", minutes=90))
    store.save(EventTemplate(name="Call", minutes=30))
    assert [t.name for t in store.all()] == ["Call", "Lesson"]
    store.save(EventTemplate(name="lesson", minutes=60))
    found = TemplateStore(tmp_path / "t.json").all()
    assert [(t.name, t.minutes) for t in found] == [("Call", 30), ("lesson", 60)]
    assert [t.name for t in store.delete(found[0].id)] == ["lesson"]


def test_guests_are_busy_free_or_unknown(world: World) -> None:
    span = {"start": "2026-12-10T09:00:00Z", "end": "2026-12-10T10:00:00Z"}
    world.google.busy = {"ann@example.com": [span], "bob@example.com": []}
    api = Api(world.sync, world.sync._google_auth)
    asked = ["ann@example.com", "bob@example.com", "eve@example.com"]
    found = api.busy_times(asked, "2026-12-10T00:00:00+01:00", "2026-12-11T00:00:00+01:00")
    assert found == {
        "ann@example.com": [["2026-12-10T09:00:00+00:00", "2026-12-10T10:00:00+00:00"]],
        "bob@example.com": [],
        "eve@example.com": None,
    }
    with pytest.raises(ValueError, match="email"):
        api.busy_times(["nobody"], "2026-12-10T00:00:00+01:00", "2026-12-11T00:00:00+01:00")


def test_events_are_saved_in_a_file_others_can_open(world: World, tmp_path: Path) -> None:
    world.sync.create_event(new_event("Gym", location="Hall; 2", notes="Bring\nwater", recurrence="daily"))
    world.now += timedelta(minutes=10)
    world.load()
    path, names = tmp_path / "out.ics", []

    def save(name: str) -> Path:
        names.append(name)
        return path

    api = Api(world.sync, world.sync._google_auth, save_file=save)
    assert api.export_events("2026-12-08", "2026-12-11", ["c"], "My: week") == 3
    assert names == ["My week.ics"]
    file = read_ics(path, "Europe/Vienna")
    assert [(e.title, e.location, e.notes) for e in file.events] == [("Gym", "Hall; 2", "Bring\nwater")] * 3
    assert b"example.com" not in path.read_bytes()
    with pytest.raises(Exception, match="no events"):
        api.export_events("2026-12-08", "2026-12-11", ["d"])


def test_an_all_day_event_keeps_its_days_in_a_file(tmp_path: Path) -> None:
    trip = Event(
        id="c:1",
        calendar_id="c",
        title="Trip",
        start=date(2026, 12, 27),
        end=date(2026, 12, 30),
        all_day=True,
    )
    path = tmp_path / "trip.ics"
    path.write_bytes(write_ics([trip], datetime.now().astimezone()))
    read = read_ics(path, "Europe/Vienna").events[0]
    assert (read.start, read.end, read.all_day) == (trip.start, trip.end, True)
