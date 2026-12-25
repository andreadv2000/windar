import re
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pytest
from PIL import Image

from test_photo import ANSWER, reader, reply
from test_sync import Env
from wincal.bridge import HELP_PAGES, Api
from wincal.services.errors import Conflict
from wincal.services.weather import WeatherService


@pytest.fixture
def api(tmp_path: Path) -> tuple[Api, Env]:
    env = Env(tmp_path)
    files = [tmp_path / "notes.txt"]
    files[0].write_text("hi")
    return Api(env.sync, env.sync._google_auth, pick_files=lambda: files), env


def test_load_refuses_empty_and_huge_ranges(api: tuple[Api, Env]) -> None:
    bridge, _ = api
    for start, end in [
        ("2026-12-02", "2026-12-01"),
        ("2026-12-01", "2026-12-01"),
        ("2020-01-01", "2035-01-01"),
    ]:
        with pytest.raises(ValueError, match="Invalid date range"):
            bridge.load(start, end)


def test_load_returns_camel_case_json(api: tuple[Api, Env]) -> None:
    bridge, _ = api
    data = bridge.load("2026-12-01", "2027-01-01")
    event = data["events"][0]
    assert set(event) >= {"id", "calendarId", "start", "end", "allDay", "responseStatus"}
    assert datetime.fromisoformat(event["start"]) == datetime(2026, 12, 9, 15, tzinfo=UTC)
    assert data["tasks"][0]["due"] == "2026-12-15"
    assert data["status"]["google"] == "ok"


def test_create_event_from_ui_payload(api: tuple[Api, Env]) -> None:
    bridge, env = api
    bridge.create_event(
        {"calendarId": "c", "title": "Eve", "start": "2026-12-24", "end": "2026-12-25", "allDay": True}
    )
    assert env.google.created[0].start == date(2026, 12, 24)


@pytest.mark.parametrize(
    "payload",
    [
        {"calendarId": "c", "title": "", "start": "2026-12-24", "end": "2026-12-25", "allDay": True},
        {"calendarId": "c", "title": "x", "start": "2026-12-24", "end": "2026-12-24", "allDay": True},
        {
            "calendarId": "c",
            "title": "x",
            "start": "2026-12-24T10:00:00",
            "end": "2026-12-24T11:00:00",
            "allDay": False,
        },  # naive times without a time zone are refused
        {
            "calendarId": "c",
            "title": "x",
            "timeZone": "Mars/Olympus",
            "start": "2026-12-24T10:00:00",
            "end": "2026-12-24T11:00:00",
            "allDay": False,
        },
        {
            "calendarId": "c",
            "title": "x",
            "start": "2026-12-24",
            "end": "2026-12-25T10:00:00Z",
            "allDay": True,
        },
    ],
)
def test_invalid_events_are_refused(api: tuple[Api, Env], payload: dict[str, object]) -> None:
    bridge, env = api
    with pytest.raises(ValueError, match="not valid"):
        bridge.create_event(payload)
    assert env.google.created == []


def test_only_public_methods_are_exposed(api: tuple[Api, Env]) -> None:
    bridge, _ = api
    public = {name for name in dir(bridge) if not name.startswith("_")}
    assert public == {
        "load",
        "set_task_completed",
        "answer_event",
        "settings",
        "change_settings",
        "open_folder",
        "event_series",
        "undo",
        "redo",
        "clear_problems",
        "search",
        "todoist_labels",
        "create_event",
        "update_event",
        "delete_event",
        "update_task",
        "delete_task",
        "connect_google",
        "connect_todoist",
        "connect_github",
        "disconnect_github",
        "github_repositories",
        "forget_shown",
        "set_shape",
        "create_task",
        "todoist_projects",
        "search_places",
        "weather",
        "search_cities",
        "set_weather_city",
        "pick_attachments",
        "connection_status",
        "choose_google_client_file",
        "disconnect_todoist",
        "add_calendar_link",
        "remove_calendar_link",
        "open_help",
        "start_github_sign_in",
        "finish_github_sign_in",
        "choose_github_repositories",
        "open_main_window",
        "open_form",
        "open_details",
        "close_window",
        "grow_window",
        "show_options",
        "set_shown",
        "set_all_shown",
        "resize_widget",
        "window_control",
        "place_maximize_button",
        "read_calendar_file",
        "import_events",
        "open_link",
        "photo_status",
        "busy_times",
        "export_events",
        "export_event",
        "templates",
        "save_template",
        "delete_template",
        "connect_icloud",
        "connect_microsoft",
        "disconnect_account",
        "sign_in_again",
        "connect_claude",
        "disconnect_claude",
        "pick_photo",
        "read_photo",
    }


def test_open_link_only_opens_google_calendar(api: tuple[Api, Env], monkeypatch: pytest.MonkeyPatch) -> None:
    bridge, _ = api
    opened: list[str] = []
    monkeypatch.setattr("webbrowser.open", opened.append)
    bridge.open_link("https://www.google.com/calendar/event?eid=abc")
    with pytest.raises(ValueError, match="Only Google"):
        bridge.open_link("https://evil.example/x")
    with pytest.raises(ValueError, match="Only Google"):
        bridge.open_link("file:///C:/Windows/System32/calc.exe")
    bridge.open_link("https://meet.google.com/abc-defg-hij")
    assert opened == ["https://www.google.com/calendar/event?eid=abc", "https://meet.google.com/abc-defg-hij"]


def test_window_controls_only_in_the_main_window(tmp_path: Path) -> None:
    env = Env(tmp_path)
    widget = Api(env.sync, env.sync._google_auth)
    with pytest.raises(ValueError, match="Not available"):
        widget.window_control("maximize")
    with pytest.raises(ValueError, match="Not available"):
        widget.place_maximize_button(1, 2, 3, 4)
    actions: list[str] = []
    places: list[tuple[float, ...]] = []
    main = Api(
        env.sync,
        env.sync._google_auth,
        window_control=actions.append,
        place_maximize_button=lambda *box: places.append(box),
    )
    main.window_control("minimize")
    main.place_maximize_button("908.5", 0, 954, 32)  # type: ignore[arg-type]  # JS may send anything
    assert actions == ["minimize"]
    assert places == [(908.5, 0.0, 954.0, 32.0)]
    with pytest.raises(ValueError, match="Invalid position"):
        main.place_maximize_button(0, 0, 1e9, 0)


def test_set_shown_checks_the_key_and_reloads(tmp_path: Path) -> None:
    env = Env(tmp_path)
    changed: list[str | None] = []
    bridge = Api(env.sync, env.sync._google_auth, on_change=changed.append)
    bridge.set_shown("google:c", False)
    assert changed == [None]
    assert bridge.show_options()["google"][0] == {
        "key": "google:c",
        "account": "google",
        "name": "Uni",
        "color": "#34c76f",
        "shown": False,
        "children": [],
    }
    with pytest.raises(ValueError):
        bridge.set_shown("../evil", True)


def test_set_all_shown_reloads_once_and_refuses_the_lot_if_one_is_wrong(tmp_path: Path) -> None:
    env = Env(tmp_path)
    changed: list[str | None] = []
    bridge = Api(env.sync, env.sync._google_auth, on_change=changed.append)
    with pytest.raises(ValueError, match="Unknown calendar"):
        bridge.set_all_shown(["google:c", "../evil"], False)
    assert changed == []
    assert bridge.show_options()["google"][0]["shown"] is True
    bridge.set_all_shown(["google:c", "todoist:project:1"], False)
    assert changed == [None]
    assert bridge.show_options()["google"][0]["shown"] is False


def test_open_form_asks_the_main_window(tmp_path: Path) -> None:
    env = Env(tmp_path)
    asked: list[tuple[str, dict[str, object]]] = []
    bridge = Api(
        env.sync, env.sync._google_auth, open_form=lambda action, detail: asked.append((action, detail))
    )
    bridge.open_form("new-event", "2026-12-26")
    bridge.open_form("new-task", "2026-12-26")
    bridge.open_form("new-task")
    bridge.open_form("edit-task", None, "abc")
    assert asked == [
        ("new-event", {"day": "2026-12-26"}),
        ("new-task", {"day": "2026-12-26"}),
        ("new-task", {"undated": True}),
        ("edit-task", {"id": "abc"}),
    ]
    for bad in (("import",), ("new-event", "nope"), ("edit-task",), ("edit-task", None, "a" * 5000)):
        with pytest.raises(ValueError):
            bridge.open_form(*bad)
    assert len(asked) == 4


def test_windows_and_change_notices(tmp_path: Path) -> None:
    env = Env(tmp_path)
    opened: list[object] = []
    changed: list[str | None] = []
    closed: list[bool] = []
    bridge = Api(
        env.sync,
        env.sync._google_auth,
        open_main=opened.append,
        open_popup=lambda kind, params, top: opened.append((kind, params, top)),
        close_window=lambda: closed.append(True),
        on_change=changed.append,
    )
    bridge.open_main_window()
    bridge.open_main_window("2026-12-20")
    bridge.open_details("event", "abc", "2026-12-15", "120.5")  # type: ignore[arg-type]  # JS may send anything
    assert opened == [
        None,
        date(2026, 12, 20),
        ("details", {"kind": "event", "id": "abc", "day": "2026-12-15"}, 120.5),
    ]
    for bad in (("note", "abc", "2026-12-15", 0), ("task", "", "2026-12-15", 0), ("task", "a", "nope", 0)):
        with pytest.raises(ValueError):
            bridge.open_details(*bad)
    with pytest.raises(ValueError):
        bridge.open_details("task", "a", "2026-12-15", -5)
    bridge.close_window()
    assert closed == [True]

    bridge.create_event(
        {"calendarId": "c", "title": "E", "start": "2026-12-24", "end": "2026-12-25", "allDay": True}
    )
    bridge.create_task({"content": "Read", "due": "2026-12-16"})
    bridge.disconnect_todoist()
    assert changed == ["2026-12-24", "2026-12-16", None]


def test_connection_status_and_disconnect(api: tuple[Api, Env]) -> None:
    bridge, _ = api
    assert bridge.connection_status() == {
        "google": {"configured": True, "connected": True, "oneClick": False},
        "microsoft": {"oneClick": False},
        "todoist": {"connected": True, "oneClick": False},
        "github": {"connected": False, "oneClick": False, "signedIn": False},
        "links": [],
        "accounts": [{"id": "google", "service": "google", "name": "", "connected": True}],
    }
    bridge.disconnect_account("google")
    bridge.disconnect_todoist()
    status = bridge.connection_status()
    assert status["google"]["connected"] is False
    assert status["todoist"]["connected"] is False


def test_unknown_help_topic_is_refused(api: tuple[Api, Env]) -> None:
    bridge, _ = api
    with pytest.raises(ValueError, match="Unknown help topic"):
        bridge.open_help("https://evil.example")


def test_the_ui_and_the_app_know_the_same_help_pages() -> None:
    types = (Path(__file__).parent.parent / "frontend/src/lib/types.ts").read_text("utf-8")
    union = types.split("export type HelpTopic =")[1].split(";")[0]
    assert set(re.findall(r'"(\w+)"', union)) == set(HELP_PAGES)
    assert all(url.startswith("https://") for url in HELP_PAGES.values())


def test_read_a_photo(tmp_path: Path) -> None:
    env = Env(tmp_path)
    path = tmp_path / "poster.png"
    Image.new("RGB", (60, 40), "red").save(path)
    chosen: list[Path | None] = [None, path]
    photos, _ = reader(lambda _: reply(ANSWER))
    bridge = Api(env.sync, env.sync._google_auth, pick_photo=lambda: chosen.pop(0), photos=photos)
    assert bridge.photo_status() == {"connected": True}
    assert bridge.pick_photo() is None  # cancelled
    picked = bridge.pick_photo()
    assert picked is not None
    assert set(picked) == {"id", "preview"}  # no path
    reading = bridge.read_photo(picked["id"])
    assert (reading["title"], reading["startDate"], reading["moreItems"]) == (
        "Jazz Night",
        "2027-01-15",
        False,
    )
    assert env.google.created == []
    with pytest.raises(ValueError, match="again"):
        bridge.read_photo("other")
    bridge.disconnect_claude()
    assert bridge.photo_status() == {"connected": False}


def test_wall_clock_times_use_the_time_zone(api: tuple[Api, Env]) -> None:
    bridge, env = api
    bridge.create_event(
        {
            "calendarId": "c",
            "title": "Call",
            "timeZone": "America/New_York",
            "start": "2026-12-24T10:00:00",
            "end": "2026-12-24T11:00:00",
            "allDay": False,
            "recurrence": "weekly",
        }
    )
    assert env.google.created[0].start == datetime(2026, 12, 24, 15, tzinfo=UTC)


def test_picked_files_are_attached_by_id(api: tuple[Api, Env]) -> None:
    bridge, env = api
    picked = bridge.pick_attachments()
    assert [(p["name"], p["size"]) for p in picked] == [("notes.txt", 2)]
    payload = {"calendarId": "c", "title": "E", "start": "2026-12-24", "end": "2026-12-25", "allDay": True}
    bridge.create_event({**payload, "attachmentIds": [picked[0]["id"]]})
    assert [p.name for p in env.drive.uploaded] == ["notes.txt"]
    with pytest.raises(ValueError, match="no longer available"):
        bridge.create_event({**payload, "attachmentIds": [picked[0]["id"]]})  # used up


def test_create_task_from_ui_payload(api: tuple[Api, Env]) -> None:
    bridge, _ = api
    task = bridge.create_task({"content": "Read", "due": "2026-12-16", "priority": 4, "projectId": "p0"})
    assert task is not None
    assert task["due"] == "2026-12-16"
    assert task["priority"] == 4
    with pytest.raises(ValueError, match="task details are not valid"):
        bridge.create_task({"content": "", "priority": 9})


def test_resize_widget_only_with_a_window(tmp_path: Path) -> None:
    env = Env(tmp_path)
    Api(env.sync, env.sync._google_auth).resize_widget(500, 900)  # popups: ignored
    sizes: list[tuple[float, float]] = []
    bridge = Api(env.sync, env.sync._google_auth, resize=lambda w, h: sizes.append((w, h)))
    bridge.resize_widget(520.4, 910)
    assert sizes == [(520.4, 910.0)]
    with pytest.raises(ValueError):
        bridge.resize_widget(-1, 900)


def _raw_task(snapshot: dict[str, Any], task_id: str) -> dict[str, Any]:
    return next(t for t in snapshot["tasks"] if t["id"] == task_id)


def test_a_conflict_reloads_the_windows(tmp_path: Path) -> None:
    env = Env(tmp_path)
    changes: list[str | None] = []
    bridge = Api(env.sync, env.sync._google_auth, on_change=changes.append)
    opened = bridge.load("2026-12-01", "2027-01-01")["events"][0]
    env.google.fail = Conflict("changed elsewhere")
    new = {"calendarId": "c", "title": "x", "start": "2026-12-24", "end": "2026-12-25", "allDay": True}
    with pytest.raises(Conflict):
        bridge.update_event(opened, new)
    assert changes == [None]


def test_update_and_delete_from_the_ui(api: tuple[Api, Env]) -> None:
    bridge, env = api
    snapshot = bridge.load("2026-12-01", "2027-01-01")
    changed = bridge.update_event(
        snapshot["events"][0],
        {
            "calendarId": "c",
            "title": "Eve",
            "start": "2026-12-24",
            "end": "2026-12-25",
            "allDay": True,
            "attachmentIds": ["ignored"],
        },
    )
    assert changed["title"] == "Eve"
    assert env.google.updated[0][1].attachment_ids == []
    bridge.delete_event("c:e1", "all")
    assert env.google.deleted == [("c:e1", "all")]
    with pytest.raises(ValueError, match="Unknown scope"):
        bridge.delete_event("c:e1", "everything")
    with pytest.raises(ValueError, match="Unknown answer"):
        bridge.answer_event("c:e1", "maybe")
    changed_task = bridge.update_task(
        _raw_task(snapshot, "t1"), {"content": "Read", "priority": 2, "due": "2026-12-16"}
    )
    assert changed_task is not None
    assert changed_task["content"] == "Read"
    bridge.delete_task("t1")
    assert env.todoist.deleted == ["t1"]
    with pytest.raises(ValueError, match="Invalid item"):
        bridge.delete_task("")


def test_weather_refuses_what_the_page_should_not_send(tmp_path: Path) -> None:
    env = Env(tmp_path)
    weather = WeatherService(tmp_path / "weather.json", tmp_path / "forecast.json")
    bridge = Api(env.sync, env.sync._google_auth, weather=weather)
    assert bridge.weather("Europe/Vienna") == {"city": None, "forecast": None, "offline": False}
    with pytest.raises(ValueError, match="Unknown time zone"):
        bridge.weather("../secrets")
    with pytest.raises(ValueError, match="Unknown language"):
        bridge.search_cities("Rome", "xx")
    with pytest.raises(ValueError, match="not valid"):
        bridge.set_weather_city({"name": "Nowhere", "latitude": 99, "longitude": 0})
