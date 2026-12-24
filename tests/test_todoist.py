import json
from collections.abc import Iterator
from datetime import UTC, date, datetime

import httpx
import pytest
import respx

from wincal.models import NewTask, Task
from wincal.services.errors import AuthRequired, Conflict, ServiceError, ServiceUnavailable
from wincal.services.todoist import (
    BASE_URL,
    TodoistClient,
    moved_due,
    parse_due,
    parse_project,
    parse_task,
)


def raw_task(**over: object) -> dict[str, object]:
    return {
        "id": "6X7rM8997g3RQmvh",
        "content": "Submit essay",
        "priority": 4,
        "checked": False,
        "completed_at": None,
        "is_deleted": False,
        "due": {
            "date": "2026-12-15",
            "is_recurring": False,
            "string": "Dec 15",
            "lang": "en",
            "timezone": None,
        },
        **over,
    }


class TestParse:
    def test_date_only(self) -> None:
        assert parse_due({"date": "2026-12-15"}) == (date(2026, 12, 15), None)

    def test_floating_time_is_local(self) -> None:
        day, moment = parse_due({"date": "2026-12-15T17:00:00.000000"})
        assert moment == datetime(2026, 12, 15, 17).astimezone()
        assert moment is not None
        assert moment.tzinfo is not None
        assert day == date(2026, 12, 15)

    def test_fixed_zone_is_converted_from_utc(self) -> None:
        _, moment = parse_due({"date": "2026-12-15T16:00:00.000000Z", "timezone": "Europe/Vienna"})
        assert moment == datetime(2026, 12, 15, 16, tzinfo=UTC)

    def test_task_without_due(self) -> None:
        task = parse_task(raw_task(due=None))
        assert task is not None
        assert (task.due, task.due_time, task.recurring) == (None, None, False)
        assert parse_task(raw_task(is_deleted=True)) is None

    def test_task_fields(self) -> None:
        task = parse_task(raw_task())
        assert task is not None
        assert (task.id, task.content, task.priority, task.completed) == (
            "6X7rM8997g3RQmvh",
            "Submit essay",
            4,
            False,
        )
        assert task.due == date(2026, 12, 15)


class TestClient:
    @pytest.fixture(autouse=True)
    def _mock_http(self) -> Iterator[None]:
        with respx.mock:
            yield

    def test_active_tasks_follows_cursor_and_sends_token(self) -> None:
        route = respx.get(f"{BASE_URL}/tasks").mock(
            side_effect=[
                httpx.Response(200, json={"results": [raw_task(id="a")], "next_cursor": "c1"}),
                httpx.Response(
                    200, json={"results": [raw_task(id="b"), raw_task(id="c", due=None)], "next_cursor": None}
                ),
            ]
        )
        tasks = TodoistClient("tok").active_tasks()
        assert [t.id for t in tasks] == ["a", "b", "c"]
        assert route.calls[0].request.headers["Authorization"] == "Bearer tok"
        assert route.calls[1].request.url.params["cursor"] == "c1"
        assert route.calls[0].request.url.params["limit"] == "200"

    def test_completed_tasks_split_into_six_week_windows(self) -> None:
        route = respx.get(f"{BASE_URL}/tasks/completed/by_due_date").mock(
            return_value=httpx.Response(200, json={"items": [raw_task(id="done", checked=True)]})
        )
        since = datetime(2026, 9, 1, tzinfo=UTC)
        until = datetime(2026, 12, 20, tzinfo=UTC)  # 110 days -> 3 windows
        tasks = TodoistClient("tok").completed_tasks(since, until)
        assert len(route.calls) == 3
        params = [c.request.url.params for c in route.calls]
        assert params[0]["since"] == "2026-09-01T00:00:00Z"
        assert params[-1]["until"] == "2026-12-20T00:00:00Z"
        assert [t.id for t in tasks] == ["done"]
        assert tasks[0].completed

    @pytest.mark.parametrize(("completed", "action"), [(True, "close"), (False, "reopen")])
    def test_set_completed(self, completed: bool, action: str) -> None:
        respx.get(f"{BASE_URL}/tasks/abc").mock(return_value=httpx.Response(200, json=raw_task(id="abc")))
        route = respx.post(f"{BASE_URL}/tasks/abc/{action}").mock(return_value=httpx.Response(204))
        TodoistClient("tok").set_completed("abc", completed)
        assert route.called

    def test_401_means_auth_required(self) -> None:
        respx.get(f"{BASE_URL}/tasks").mock(return_value=httpx.Response(401))
        with pytest.raises(AuthRequired):
            TodoistClient("bad").check_token()

    def test_network_error_means_unavailable(self) -> None:
        respx.get(f"{BASE_URL}/tasks").mock(side_effect=httpx.ConnectError("offline"))
        with pytest.raises(ServiceUnavailable):
            TodoistClient("tok").active_tasks()

    def test_server_error_means_unavailable(self) -> None:
        respx.get(f"{BASE_URL}/tasks").mock(return_value=httpx.Response(503))
        with pytest.raises(ServiceUnavailable):
            TodoistClient("tok").active_tasks()

    def test_other_client_error(self) -> None:
        respx.get(f"{BASE_URL}/tasks/x").mock(return_value=httpx.Response(404))
        with pytest.raises(ServiceError):
            TodoistClient("tok").set_completed("x", True)


class TestRobustness:
    @pytest.fixture(autouse=True)
    def _mock_http(self) -> Iterator[None]:
        with respx.mock:
            yield

    def test_html_instead_of_json_is_offline(self) -> None:
        respx.get(f"{BASE_URL}/tasks").mock(return_value=httpx.Response(200, text="<html>Wi-Fi login</html>"))
        with pytest.raises(ServiceUnavailable):
            TodoistClient("tok").active_tasks()

    def test_an_odd_task_is_skipped(self) -> None:
        odd = raw_task(id="odd", due={"date": "not a date"})
        respx.get(f"{BASE_URL}/tasks").mock(
            return_value=httpx.Response(200, json={"results": [odd, raw_task(id="ok")], "next_cursor": None})
        )
        assert [t.id for t in TodoistClient("tok").active_tasks()] == ["ok"]


def test_parse_project_colors_and_inbox() -> None:
    inbox = parse_project({"id": "1", "name": "Inbox", "color": "charcoal", "inbox_project": True})
    assert inbox is not None
    assert (inbox.color, inbox.is_inbox) == ("#808080", True)
    by_id = parse_project({"id": "2", "name": "Uni", "color": 31})
    assert by_id is not None
    assert by_id.color == "#DC4C3E"
    unknown = parse_project({"id": "3", "name": "X", "color": "neon"})
    assert unknown is not None
    assert unknown.color == "#808080"
    assert parse_project({"id": "4", "name": "Old", "is_archived": True}) is None


@respx.mock
def test_projects_put_inbox_first() -> None:
    respx.get(f"{BASE_URL}/projects").mock(
        return_value=httpx.Response(
            200,
            json={
                "results": [
                    {"id": "2", "name": "Uni", "color": "red"},
                    {"id": "1", "name": "Inbox", "color": "grey", "inbox_project": True},
                ],
                "next_cursor": None,
            },
        )
    )
    assert [p.name for p in TodoistClient("tok").projects()] == ["Inbox", "Uni"]


@respx.mock
def test_create_task_sends_fields() -> None:
    route = respx.post(f"{BASE_URL}/sync").mock(side_effect=_sync_ok)
    respx.get(f"{BASE_URL}/tasks/new").mock(
        return_value=httpx.Response(200, json=raw_task(id="new", content="Read"))
    )
    new = NewTask(content="Read", due=date(2026, 12, 15), priority=3, project_id="p1", notes="ch. 4")
    created = TodoistClient("tok").create_task(new).task
    command = json.loads(route.calls[0].request.content)["commands"][0]
    assert command["type"] == "item_add"
    assert command["args"] == {
        "content": "Read",
        "priority": 3,
        "description": "ch. 4",
        "project_id": "p1",
        "due": {"date": "2026-12-15"},
    }
    assert created is not None
    assert created.id == "new"


@respx.mock
def test_sections_and_task_project_ids() -> None:
    respx.get(f"{BASE_URL}/sections").mock(
        return_value=httpx.Response(
            200,
            json={
                "results": [
                    {"id": "s1", "project_id": "p1", "name": "Errands"},
                    {"id": "s2", "project_id": "p1", "name": "Old", "is_archived": True},
                ],
                "next_cursor": None,
            },
        )
    )
    assert [(s.id, s.project_id, s.name) for s in TodoistClient("tok").sections()] == [
        ("s1", "p1", "Errands")
    ]
    parsed = parse_task(raw_task(project_id="p1", section_id="s1"))
    assert parsed is not None
    assert (parsed.project_id, parsed.section_id) == ("p1", "s1")
    plain = parse_task(raw_task(project_id="p1", section_id=None))
    assert plain is not None
    assert plain.section_id is None


def test_task_details_are_read() -> None:
    task = parse_task(raw_task(description="ch. 4", labels=["uni", "reading"]))
    assert task is not None
    assert (task.description, task.labels) == ("ch. 4", ["uni", "reading"])


def _edit(raw: dict[str, object], *, now: dict[str, object] | None = None, **change: object) -> Task | None:
    """Open `raw` in the form, change some fields and save; `now` is what Todoist holds by then."""
    original = parse_task(raw)
    assert original is not None
    respx.get(f"{BASE_URL}/tasks/t1").mock(return_value=httpx.Response(200, json=now or raw))
    form = {
        "content": original.content,
        "due": original.due,
        "priority": original.priority,
        "project_id": original.project_id,
        "notes": original.description,
    }
    return TodoistClient("tok").update_task(original, NewTask.model_validate({**form, **change})).task


def _due(value: str, **over: object) -> dict[str, object]:
    return {"date": value, "timezone": None, "string": "x", "lang": "en", "is_recurring": False, **over}


def _sync_ok(request: httpx.Request) -> httpx.Response:
    command = json.loads(request.content)["commands"][0]
    made = {"temp_id_mapping": {command["temp_id"]: "new"}} if "temp_id" in command else {}
    return httpx.Response(200, json={"sync_status": {command["uuid"]: "ok"}, **made})


@respx.mock
def test_renaming_a_task_sends_only_its_title() -> None:
    raw = raw_task(id="t1", project_id="p1", due=_due("2026-12-15T15:00:00", is_recurring=True))
    route = respx.post(f"{BASE_URL}/tasks/t1").mock(return_value=httpx.Response(200, json=raw))
    changed = _edit(raw, content="Renamed")  # no date, so no lost time or repetition; no move either
    assert json.loads(route.calls[0].request.content) == {"content": "Renamed"}
    assert changed is not None
    assert changed.due_time is not None


@respx.mock
def test_saving_without_changes_writes_nothing() -> None:
    assert _edit(raw_task(id="t1")) is not None
    assert [c.request.method for c in respx.calls] == ["GET"]


@respx.mock
def test_moving_a_plain_date() -> None:
    raw = raw_task(id="t1")
    route = respx.post(f"{BASE_URL}/tasks/t1").mock(return_value=httpx.Response(200, json=raw))
    _edit(raw, due=date(2026, 12, 18))
    assert json.loads(route.calls[0].request.content) == {"due_date": "2026-12-18"}


@respx.mock
def test_moving_a_repeating_task_keeps_its_time_and_rule() -> None:
    raw = raw_task(
        id="t1", due=_due("2026-12-14T15:00:00", string="ogni lun alle 15", lang="it", is_recurring=True)
    )
    route = respx.post(f"{BASE_URL}/sync").mock(side_effect=_sync_ok)
    _edit(raw, due=date(2026, 12, 16), content="Renamed")
    command = json.loads(route.calls[0].request.content)["commands"][0]
    assert command["type"] == "item_update"
    assert command["args"] == {
        "id": "t1",
        "content": "Renamed",
        "due": {
            "date": "2026-12-16T15:00:00",
            "timezone": None,
            "string": "ogni lun alle 15",
            "lang": "it",
            "is_recurring": True,
        },
    }


def test_a_fixed_zone_time_keeps_the_local_hour() -> None:
    due = _due("2026-12-15T16:00:00Z", timezone="Europe/Vienna")
    _, before = parse_due(due)
    day, after = parse_due(moved_due(due, date(2027, 7, 1)))  # the other side of a clock change
    assert before is not None
    assert after is not None
    assert (day, after.time()) == (date(2027, 7, 1), before.time())


@respx.mock
def test_a_refused_sync_command_is_an_error() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        command = json.loads(request.content)["commands"][0]
        return httpx.Response(200, json={"sync_status": {command["uuid"]: {"error": "Invalid date"}}})

    respx.post(f"{BASE_URL}/sync").mock(side_effect=refuse)
    with pytest.raises(ServiceError, match="Invalid date"):
        _edit(raw_task(id="t1", due=_due("2026-12-15T15:00:00")), due=date(2026, 12, 16))


@respx.mock
def test_update_task_moves_and_clears_the_date() -> None:
    move = respx.post(f"{BASE_URL}/tasks/t1/move").mock(return_value=httpx.Response(200, json={}))
    route = respx.post(f"{BASE_URL}/tasks/t1").mock(
        return_value=httpx.Response(200, json=raw_task(id="t1", due=None))
    )
    changed = _edit(raw_task(id="t1", project_id="p1"), project_id="p2", due=None)
    assert json.loads(move.calls[0].request.content) == {"project_id": "p2"}
    assert json.loads(route.calls[0].request.content) == {"due_string": "no date"}
    assert changed is not None
    assert changed.due is None


@respx.mock
def test_a_task_field_changed_on_both_sides_is_a_conflict() -> None:
    raw = raw_task(id="t1")
    route = respx.post(f"{BASE_URL}/tasks/t1").mock(return_value=httpx.Response(200, json=raw))
    with pytest.raises(Conflict, match="title"):
        _edit(raw, now=raw_task(id="t1", content="Theirs"), content="Mine")
    assert not route.called
    _edit(raw, now=raw_task(id="t1", content="Theirs"), priority=1)  # different fields: both changes stay
    assert json.loads(route.calls[0].request.content) == {"priority": 1}


@respx.mock
def test_a_task_gone_meanwhile_is_a_conflict() -> None:
    original = parse_task(raw_task(id="t1"))
    assert original is not None
    respx.get(f"{BASE_URL}/tasks/t1").mock(return_value=httpx.Response(404))
    with pytest.raises(Conflict, match="completed or deleted"):
        TodoistClient("tok").update_task(original, NewTask(content="x"))


@respx.mock
def test_delete_task_and_a_gone_one() -> None:
    respx.get(f"{BASE_URL}/tasks/t1").mock(return_value=httpx.Response(200, json=raw_task(id="t1")))
    respx.get(f"{BASE_URL}/tasks").mock(return_value=httpx.Response(200, json={"results": []}))
    route = respx.delete(f"{BASE_URL}/tasks/t1").mock(side_effect=[httpx.Response(204), httpx.Response(404)])
    TodoistClient("tok").delete_task("t1")
    TodoistClient("tok").delete_task("t1")
    assert route.call_count == 2
