"""A connection that breaks after a write arrived: trying again must neither lose nor repeat anything."""

from collections.abc import Callable
from copy import deepcopy
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

from test_changes import World, edit, new_event
from wincal.models import NewTask
from wincal.services.errors import Conflict, ServiceError, ServiceUnavailable

GUEST = ["ann@example.com"]
DAY = timedelta(days=1)


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(tmp_path)


def later(world: World) -> None:
    world.now += timedelta(minutes=10)
    world.load()


def longer(w: World) -> None:
    opened = w.event("Gym", 12)
    w.sync.update_event(opened, edit(opened, end=opened.end + timedelta(hours=1)), "all")


def change(which: str = "Gym", day: int = 12, scope: Any = "one", **how: Any) -> Callable[[World], None]:
    def run(w: World) -> None:
        opened = w.event(which, day)
        w.sync.update_event(opened, edit(opened, notify_guests=True, **how), scope)

    return run


def change_task(w: World) -> None:
    opened = w.task("Read")
    form = {"content": "Read more", "due": "2026-12-10", "due_time": "09:00", "project_id": "p2"}
    w.sync.update_task(opened, NewTask.model_validate(form))


ACTIONS: dict[str, Callable[[World], object]] = {
    "create": lambda w: w.sync.create_event(new_event("New", guests=GUEST, notify_guests=True)),
    "create series": lambda w: w.sync.create_event(new_event("New", recurrence="weekly")),
    "change": change("Single", 9, title="Other"),
    "move calendar": change("Single", 9, title="Other", calendar_id="d"),
    "change one": change(title="Other"),
    "split": change(scope="following", title="Other"),
    "split and move": change(scope="following", by=DAY),
    "longer series": longer,
    "move series": change(scope="all", by=DAY),
    "delete": lambda w: w.sync.delete_event(w.event("Single").id, notify=True),
    "delete following": lambda w: w.sync.delete_event(w.event("Gym", 12).id, scope="following", notify=True),
    "delete series": lambda w: w.sync.delete_event(w.event("Gym", 12).id, scope="all", notify=True),
    "create task": lambda w: w.sync.create_task(NewTask.model_validate({"content": "New"})),
    "change task": change_task,
    "delete task": lambda w: w.sync.delete_task(w.task("Read").id),
    "complete": lambda w: w.sync.set_task_completed(w.task("Read").id, True),
    "complete repeating": lambda w: w.sync.set_task_completed(w.task("Water").id, True),
}


def prepared(path: Path) -> World:
    path.mkdir()
    w = World(path)
    w.sync.create_event(new_event(recurrence="daily", guests=GUEST))
    w.sync.create_event(new_event("Single", day=9, guests=GUEST))
    parent = w.todoist.add(content="Read", due={"date": "2026-12-08"})
    w.todoist.add(content="Page 1", parent_id=parent)
    due = {"date": "2026-12-08", "is_recurring": True, "string": "every tuesday", "lang": "en"}
    w.todoist.add(content="Water", due=due)
    w.google.emails.clear()
    later(w)
    return w


def contents(w: World) -> Any:
    """What is in both services, without ids and versions."""
    events = [
        (calendar, e["summary"], e["start"], e["end"], e.get("recurrence"), len(e.get("attendees", [])))
        for calendar, all_events in w.google.calendars.items()
        for e in all_events.values()
        if e["status"] != "cancelled"
        # An occurrence that was changed and set back stays apart, but looks like the others.
        and not (e.get("recurringEventId") and e["summary"] == "Gym")
    ]
    names = {i: t["content"] for i, t in w.todoist.tasks.items()}
    tasks = [
        (
            t["content"],
            str((t["due"] or {}).get("date")),
            t["project_id"],
            t["checked"],
            names.get(t["parent_id"]),
        )
        for t in w.todoist.tasks.values()
    ]
    return deepcopy((sorted(events, key=str), sorted(tasks, key=str)))


def emails(w: World) -> list[str]:
    return [method for method, _ in w.google.emails]


def lose(w: World, number: int) -> None:
    for server in (w.google, w.todoist):
        server.lose_answers, server.answer_first, server.writes = 1, number, 0


@pytest.mark.parametrize("action", ACTIONS.values(), ids=ACTIONS.keys())
def test_every_write_can_lose_its_answer(tmp_path: Path, action: Callable[[World], object]) -> None:
    right = prepared(tmp_path / "right")
    before = contents(right)
    writes = right.google.writes + right.todoist.writes
    action(right)
    later(right)
    after, told = contents(right), emails(right)
    writes = right.google.writes + right.todoist.writes - writes
    assert writes
    assert after != before
    right.sync.undo()
    undone, told_undone = contents(right), emails(right)
    assert undone == before

    for number in range(writes):
        for restart in (False, True):
            w = prepared(tmp_path / f"{number}{restart}")
            lose(w, number)
            action(w)
            assert w.google.lose_answers + w.todoist.lose_answers == 1
            if restart:
                w.start()
            later(w)
            assert w.load().status.problems == []
            assert w.load().status.pending == 0
            assert (contents(w), emails(w)) == (after, told)
            if not restart:
                w.sync.undo()
                assert (contents(w), emails(w)) == (undone, told_undone)

    for number in range(3):
        w = prepared(tmp_path / f"undo {number}")
        action(w)
        lose(w, number)
        try:
            w.sync.undo()
        except ServiceUnavailable:
            w.sync.undo()
        assert (contents(w), emails(w)) == (undone, told_undone)


def test_undo_finishes_a_change_that_may_have_arrived(world: World) -> None:
    world.sync.create_event(new_event())
    world.google.lose_answers = 1
    world.sync.delete_event(world.event("Gym").id)
    world.offline = True
    with pytest.raises(ServiceUnavailable):
        world.sync.undo()
    world.offline = False
    assert world.sync.undo() == "Delete “Gym”"
    later(world)
    assert world.days("Gym") == [8]


def test_a_new_series_edited_after_its_answer_was_lost(world: World) -> None:
    world.google.lose_answers = 1
    made = world.sync.create_event(new_event(recurrence="weekly"))
    world.offline = True
    world.sync.update_event(made, edit(made, title="Yoga"))
    world.offline = False
    later(world)
    assert (world.days("Gym"), world.days("Yoga")) == ([], [8, 15, 22, 29])


def test_attachments_with_a_lost_answer_make_one_event(world: World) -> None:
    class Drive:
        def upload(self, path: Path) -> dict[str, str]:
            return {"fileUrl": "https://drive.example/1", "title": path.name}

    first = world.sync.accounts._first
    world.sync.accounts._first = replace(first, drive=Drive())  # type: ignore[arg-type]
    world.google.lose_answers = 1
    world.sync.create_event(new_event(), [Path("plan.pdf")])
    later(world)
    assert world.days("Gym") == [8]
    assert world.raw("Gym")["attachments"][0]["title"] == "plan.pdf"


@pytest.mark.parametrize("then", ["delete", "edit"])
def test_an_event_moved_offline_can_be_changed_again(world: World, then: str) -> None:
    world.sync.create_event(new_event())
    opened = world.event("Gym")
    world.offline = True
    world.sync.update_event(opened, edit(opened, calendar_id="d"))
    moved = world.event("Gym")
    if then == "delete":
        world.sync.delete_event(moved.id)
    else:
        world.sync.update_event(moved, edit(moved, title="Yoga"))
    world.offline = False
    later(world)
    assert world.load().status.problems == []
    assert [(e.title, e.calendar_id) for e in world.load().events] == (
        [] if then == "delete" else [("Yoga", "d")]
    )


def test_a_window_may_still_know_an_event_by_its_old_calendar(world: World) -> None:
    world.sync.create_event(new_event())
    opened = world.event("Gym")
    world.sync.update_event(opened, edit(opened, calendar_id="d"))
    world.sync.undo()
    world.sync.redo()
    world.sync.delete_event(opened.id)
    later(world)
    assert world.load().events == []


def test_a_task_with_a_later_date_elsewhere_is_not_completed(world: World) -> None:
    due = {"date": "2026-12-08", "is_recurring": True, "string": "every tuesday", "lang": "en"}
    task_id = world.todoist.add(content="Water", due=due)
    world.load()
    world.todoist.tasks[task_id]["due"]["date"] = "2026-12-10"
    with pytest.raises(Conflict):
        world.sync.set_task_completed(task_id, True)
    assert world.todoist.tasks[task_id]["due"]["date"] == "2026-12-10"


def test_a_refused_split_leaves_the_series_alone(world: World) -> None:
    world.sync.create_event(new_event(recurrence="daily"))
    opened = world.event("Gym", 12)
    before = contents(world)
    handle = world.google.handle

    def refuse(request: Any) -> Any:
        response = handle(request) if request.method != "PATCH" else None
        return response or type(handle(request))(400)

    world.google.handle = refuse  # type: ignore[method-assign]
    with pytest.raises(ServiceError):
        world.sync.update_event(opened, edit(opened, title="Yoga"), "following")
    assert "Yoga" not in str(contents(world))
    assert len(contents(world)[0]) == len(before[0])


# ---- days of a series ------------------------------------------------------------------------------


def test_deleted_occurrences_stay_deleted_when_the_rest_moves(world: World) -> None:
    world.sync.create_event(new_event(recurrence="daily"))
    world.sync.delete_event(world.event("Gym", 12).id, scope="following")
    repeat = world.sync.event_series(world.event("Gym", 9).id).repeat
    assert repeat
    assert str(repeat.until) == "2026-12-11"
    opened = world.event("Gym", 9)
    world.sync.update_event(opened, edit(opened, by=timedelta(minutes=30)), "all")
    assert world.days("Gym") == [8, 9, 10, 11]


@pytest.mark.parametrize(
    ("scope", "day", "by", "start", "days"),
    [
        ("all", 9, 1, "07", [7, 10, 14, 17, 21, 24, 28, 31]),
        ("all", 7, 3, "09", [9, 10, 16, 17, 23, 24, 30, 31]),
        ("all", 9, 7, "14", [14, 16, 21, 23, 28, 30]),
        ("following", 14, 3, "07", [7, 9, 16, 17, 23, 24, 30, 31]),
    ],
)
def test_moving_one_weekday_of_a_series(  # noqa: PLR0917
    world: World, scope: Any, day: int, by: int, start: str, days: list[int]
) -> None:
    world.sync.create_event(new_event(day=7, recurrence={"freq": "weekly", "days": ["MO", "WE"]}))
    opened = world.event("Gym", day)
    world.sync.update_event(opened, edit(opened, by=by * DAY), scope)
    assert world.days("Gym") == days
    assert world.raw("Gym")["start"]["dateTime"].startswith(f"2026-12-{start}T10:00")


def test_a_series_starts_on_its_newly_chosen_weekday(world: World) -> None:
    world.sync.create_event(new_event(day=7, recurrence="weekly"))
    opened = world.event("Gym", 7)
    world.sync.update_event(opened, edit(opened, recurrence={"freq": "weekly", "days": ["TU"]}), "all")
    assert world.raw("Gym")["start"]["dateTime"].startswith("2026-12-08T10:00")
    assert world.days("Gym") == [8, 15, 22, 29]
