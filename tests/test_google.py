import json
from collections.abc import Iterator
from datetime import UTC, date, datetime
from pathlib import Path

import google.auth.exceptions
import httpx
import pytest
import respx
from google.oauth2.credentials import Credentials
from pydantic import ValidationError

from wincal.models import Event, NewEvent, Repeat
from wincal.services.errors import AuthRequired, Conflict, ServiceUnavailable
from wincal.services.google_auth import GoogleAuth
from wincal.services.google_calendar import (
    BASE_URL,
    GoogleCalendarClient,
    event_body,
    parse_calendar,
    parse_event,
    split_event_id,
)
from wincal.services.google_drive import UPLOAD_URL, GoogleDriveClient
from wincal.services.secrets import GOOGLE_REFRESH_TOKEN, MemoryStore

CAL = "abc123@group.calendar.google.com"
EVENTS_URL = f"{BASE_URL}/calendars/abc123%40group.calendar.google.com/events"


def timed(**over: object) -> dict[str, object]:
    return {
        "id": "e1",
        "status": "confirmed",
        "summary": "Photography class",
        "location": "Studio 5",
        "start": {"dateTime": "2026-12-09T20:00:00+01:00", "timeZone": "Europe/Vienna"},
        "end": {"dateTime": "2026-12-09T22:00:00+01:00", "timeZone": "Europe/Vienna"},
        **over,
    }


class TestParse:
    def test_calendar(self) -> None:
        cal = parse_calendar(
            {
                "id": CAL,
                "summary": "Uni",
                "summaryOverride": "University",
                "backgroundColor": "#34c76f",
                "accessRole": "owner",
                "selected": True,
            }
        )
        assert (cal.name, cal.color, cal.can_write) == ("University", "#34c76f", True)
        assert not parse_calendar({"id": "x", "accessRole": "reader"}).can_write

    def test_timed_event(self) -> None:
        event = parse_event(timed(), CAL)
        assert event is not None
        assert event.id == f"{CAL}:e1"
        assert not event.all_day
        assert event.start == datetime(2026, 12, 9, 19, tzinfo=UTC)
        assert isinstance(event.start, datetime)
        assert event.start.tzinfo is not None

    def test_all_day_event(self) -> None:
        event = parse_event(timed(start={"date": "2026-12-25"}, end={"date": "2026-12-26"}), CAL)
        assert event is not None
        assert event.all_day
        assert (event.start, event.end) == (date(2026, 12, 25), date(2026, 12, 26))

    def test_response_status_and_hidden_events(self) -> None:
        invited = parse_event(
            timed(attendees=[{"email": "x", "self": True, "responseStatus": "needsAction"}]), CAL
        )
        assert invited is not None
        assert invited.response_status == "needsAction"
        declined = timed(attendees=[{"self": True, "responseStatus": "declined"}])
        assert parse_event(declined, CAL) is None
        assert parse_event(timed(status="cancelled"), CAL) is None

    def test_untitled_event(self) -> None:
        event = parse_event(timed(summary=None, location=""), CAL)
        assert event is not None
        assert (event.title, event.location) == ("(No title)", None)


class TestClient:
    @pytest.fixture(autouse=True)
    def _mock_http(self) -> Iterator[None]:
        with respx.mock:
            yield

    def client(self) -> GoogleCalendarClient:
        return GoogleCalendarClient(lambda: "access-token")

    def test_calendars_keeps_selected_or_listed(self) -> None:
        items = [
            {"id": "a", "summary": "A", "selected": True, "accessRole": "owner"},
            {"id": "b", "summary": "B", "selected": False, "accessRole": "reader"},
            {"id": "c", "summary": "C", "selected": True, "deleted": True},
        ]
        route = respx.get(f"{BASE_URL}/users/me/calendarList").mock(
            return_value=httpx.Response(200, json={"items": items})
        )
        assert [c.id for c in self.client().calendars()] == ["a"]
        assert [c.id for c in self.client().calendars(["b"])] == ["b"]
        assert route.calls[0].request.headers["Authorization"] == "Bearer access-token"

    def test_events_paginates_and_expands_recurrences(self) -> None:
        route = respx.get(EVENTS_URL).mock(
            side_effect=[
                httpx.Response(200, json={"items": [timed(id="1")], "nextPageToken": "p2"}),
                httpx.Response(200, json={"items": [timed(id="2"), timed(id="3", status="cancelled")]}),
            ]
        )
        events = self.client().events(CAL, date(2026, 12, 1), date(2027, 1, 1))
        assert [e.id for e in events] == [f"{CAL}:1", f"{CAL}:2"]
        first = route.calls[0].request.url.params
        assert first["singleEvents"] == "true"
        assert datetime.fromisoformat(first["timeMin"]) == datetime(2026, 12, 1).astimezone()
        assert route.calls[1].request.url.params["pageToken"] == "p2"

    def test_create_timed_event(self) -> None:
        route = respx.post(EVENTS_URL).mock(return_value=httpx.Response(200, json=timed(id="new")))
        start = datetime(2026, 12, 17, 14).astimezone()
        new = NewEvent(
            calendar_id=CAL,
            title="Study",
            location="Library",
            start=start,
            end=start.replace(hour=15),
            all_day=False,
        )
        event = self.client().create(new).event
        body = json.loads(route.calls[0].request.content)
        assert body["summary"] == "Study"
        assert body["location"] == "Library"
        assert datetime.fromisoformat(body["start"]["dateTime"]) == start
        assert event is not None
        assert event.id == f"{CAL}:new"

    def test_create_all_day_event_sends_dates(self) -> None:
        route = respx.post(EVENTS_URL).mock(
            return_value=httpx.Response(
                200, json=timed(start={"date": "2026-12-24"}, end={"date": "2026-12-25"})
            )
        )
        new = NewEvent(
            calendar_id=CAL, title="Eve", start=date(2026, 12, 24), end=date(2026, 12, 25), all_day=True
        )
        self.client().create(new)
        body = json.loads(route.calls[0].request.content)
        assert body["start"] == {"date": "2026-12-24"}
        assert "location" not in body

    def test_offline(self) -> None:
        respx.get(EVENTS_URL).mock(side_effect=httpx.ConnectTimeout("slow"))
        with pytest.raises(ServiceUnavailable):
            self.client().events(CAL, date(2026, 12, 1), date(2026, 12, 2))


class TestAuth:
    @pytest.fixture
    def secret_file(self, tmp_path: Path) -> Path:
        path = tmp_path / "client_secret.json"
        path.write_text(
            json.dumps(
                {
                    "installed": {
                        "client_id": "id",
                        "client_secret": "s",
                        "token_uri": "https://oauth2.googleapis.com/token",
                    }
                }
            )
        )
        return path

    def test_not_connected(self, secret_file: Path) -> None:
        auth = GoogleAuth(secret_file, MemoryStore())
        assert auth.is_configured()
        assert not auth.is_authorized()
        with pytest.raises(AuthRequired):
            auth.access_token()

    def test_missing_client_file(self, tmp_path: Path) -> None:
        auth = GoogleAuth(tmp_path / "nope.json", MemoryStore({GOOGLE_REFRESH_TOKEN: "r"}))
        assert not auth.is_configured()
        with pytest.raises(AuthRequired):
            auth.access_token()

    def test_refresh_gives_token(self, secret_file: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        def fake_refresh(self: Credentials, request: object) -> None:
            self.token = "fresh"  # noqa: S105
            self.expiry = datetime(2999, 1, 1)

        monkeypatch.setattr(Credentials, "refresh", fake_refresh)
        auth = GoogleAuth(secret_file, MemoryStore({GOOGLE_REFRESH_TOKEN: "r"}))
        assert auth.access_token() == "fresh"

    def test_revoked_token_is_forgotten(self, secret_file: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        def revoked(self: Credentials, request: object) -> None:
            raise google.auth.exceptions.RefreshError("invalid_grant")  # type: ignore[no-untyped-call]

        monkeypatch.setattr(Credentials, "refresh", revoked)
        store = MemoryStore({GOOGLE_REFRESH_TOKEN: "r"})
        auth = GoogleAuth(secret_file, store)
        with pytest.raises(AuthRequired):
            auth.access_token()
        assert GOOGLE_REFRESH_TOKEN not in store.values


class TestAuthFailures:
    def test_temporary_refresh_failure_keeps_the_token(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def unavailable(self: Credentials, request: object) -> None:
            raise google.auth.exceptions.RefreshError("temporarily_unavailable", retryable=True)  # type: ignore[no-untyped-call]

        monkeypatch.setattr(Credentials, "refresh", unavailable)
        secret = tmp_path / "client_secret.json"
        secret.write_text(json.dumps({"installed": {"client_id": "i", "client_secret": "s"}}))
        store = MemoryStore({GOOGLE_REFRESH_TOKEN: "r"})
        with pytest.raises(ServiceUnavailable):
            GoogleAuth(secret, store).access_token()
        assert store.values[GOOGLE_REFRESH_TOKEN] == "r"

    @pytest.mark.parametrize(
        "content", ["not json", "[]", '{"web": {}}', '{"installed": {"client_id": "i"}}']
    )
    def test_wrong_client_file_is_auth_required(self, tmp_path: Path, content: str) -> None:
        secret = tmp_path / "client_secret.json"
        secret.write_text(content)
        auth = GoogleAuth(secret, MemoryStore({GOOGLE_REFRESH_TOKEN: "r"}))
        with pytest.raises(AuthRequired):
            auth.access_token()
        with pytest.raises(AuthRequired):
            auth.authorize()


def test_event_body_with_zone_repeat_and_notes() -> None:
    new = NewEvent.model_validate(
        {
            "calendarId": CAL,
            "title": "Gym",
            "timeZone": "Europe/Vienna",
            "start": "2026-12-15T08:00:00",
            "end": "2026-12-15T09:00:00",
            "allDay": False,
            "recurrence": "weekly",
            "notes": "Bring shoes",
        }
    )
    body = event_body(new)
    assert body["start"] == {"dateTime": "2026-12-15T08:00:00", "timeZone": "Europe/Vienna"}
    assert body["recurrence"] == ["RRULE:FREQ=WEEKLY"]
    assert body["description"] == "Bring shoes"


def test_repeating_timed_event_needs_a_zone() -> None:
    start = datetime(2026, 12, 15, 8, tzinfo=UTC)
    with pytest.raises(ValueError, match="time zone"):
        NewEvent(
            calendar_id=CAL,
            title="x",
            start=start,
            end=start.replace(hour=9),
            all_day=False,
            recurrence=Repeat(freq="daily"),
        )


@respx.mock
def test_create_with_attachments_flags_support() -> None:
    route = respx.post(EVENTS_URL).mock(return_value=httpx.Response(200, json=timed(id="new")))
    start = datetime(2026, 12, 17, 14, tzinfo=UTC)
    new = NewEvent(calendar_id=CAL, title="T", start=start, end=start.replace(hour=15), all_day=False)
    GoogleCalendarClient(lambda: "t").create(new, [{"fileUrl": "https://drive/x", "title": "x"}])
    request = route.calls[0].request
    assert request.url.params["supportsAttachments"] == "true"
    assert json.loads(request.content)["attachments"][0]["title"] == "x"


@respx.mock
def test_drive_upload_returns_an_attachment(tmp_path: Path) -> None:
    doc = tmp_path / "plan.pdf"
    doc.write_bytes(b"%PDF-1.7")
    start = respx.post(UPLOAD_URL).mock(
        return_value=httpx.Response(200, headers={"Location": "https://upload.example/session1"})
    )
    put = respx.put("https://upload.example/session1").mock(
        return_value=httpx.Response(
            200,
            json={
                "id": "f1",
                "name": "plan.pdf",
                "mimeType": "application/pdf",
                "webViewLink": "https://d/f1",
            },
        )
    )
    attachment = GoogleDriveClient(lambda: "t").upload(doc)
    assert attachment == {
        "fileUrl": "https://d/f1",
        "title": "plan.pdf",
        "mimeType": "application/pdf",
        "fileId": "f1",
    }
    assert start.calls[0].request.headers["X-Upload-Content-Type"] == "application/pdf"
    assert put.calls[0].request.content == b"%PDF-1.7"


@respx.mock
def test_drive_without_scope_asks_to_reconnect(tmp_path: Path) -> None:
    doc = tmp_path / "a.txt"
    doc.write_text("a")
    respx.post(UPLOAD_URL).mock(return_value=httpx.Response(403, json={"error": "insufficientPermissions"}))
    with pytest.raises(AuthRequired, match="Reconnect"):
        GoogleDriveClient(lambda: "t").upload(doc)


def test_install_client_file_checks_and_signs_out(tmp_path: Path) -> None:
    secrets = MemoryStore({GOOGLE_REFRESH_TOKEN: "old"})
    target = tmp_path / "config" / "client_secret.json"
    target.parent.mkdir()
    auth = GoogleAuth(target, secrets)
    bad = tmp_path / "web.json"
    bad.write_text('{"web": {"client_id": "i", "client_secret": "s"}}')
    with pytest.raises(AuthRequired, match="Desktop app"):
        auth.install_client_file(bad)
    assert not target.exists()
    good = tmp_path / "client_secret_123.json"
    good.write_text('{"installed": {"client_id": "i", "client_secret": "s"}}')
    auth.install_client_file(good)
    assert auth.is_configured()
    assert not auth.is_authorized()  # a new client needs a new sign-in


def test_alerts_and_reminders() -> None:
    def new(alert: object) -> NewEvent:
        return NewEvent.model_validate(
            {
                "calendarId": "c",
                "title": "Gym",
                "start": "2026-12-15",
                "end": "2026-12-16",
                "allDay": True,
                "alert": alert,
            }
        )

    assert "reminders" not in event_body(new("default"))
    assert event_body(new("none"))["reminders"] == {"useDefault": False, "overrides": []}
    assert event_body(new(10))["reminders"] == {
        "useDefault": False,
        "overrides": [{"method": "popup", "minutes": 10}],
    }
    with pytest.raises(ValidationError):
        new(-5)

    calendar = parse_calendar(
        {
            "id": "c",
            "summary": "Uni",
            "accessRole": "owner",
            "defaultReminders": [{"method": "popup", "minutes": 30}, {"method": "email", "minutes": 60}],
        }
    )
    assert calendar.default_reminders == [30]
    raw = {"id": "e", "summary": "Gym", "start": {"date": "2026-12-15"}, "end": {"date": "2026-12-16"}}
    own = parse_event(
        {**raw, "reminders": {"useDefault": False, "overrides": [{"method": "popup", "minutes": 5}]}},
        "c",
        calendar,
    )
    default = parse_event({**raw, "reminders": {"useDefault": True}}, "c", calendar)
    assert own is not None and own.reminders == [5]
    linked = parse_event({**raw, "htmlLink": "https://www.google.com/calendar/event?eid=x"}, "c")
    spoofed = parse_event({**raw, "htmlLink": "https://evil.example/calendar"}, "c")
    assert linked is not None and linked.link == "https://www.google.com/calendar/event?eid=x"
    assert spoofed is not None and spoofed.link is None
    assert default is not None and default.reminders == [30] and default.calendar_name == "Uni"


def test_event_details_are_read() -> None:
    raw = timed(
        description="Bring the slides",
        recurringEventId="series",
        reminders={"useDefault": False, "overrides": [{"method": "popup", "minutes": 10}]},
        attendees=[
            {"email": "me@x.at", "self": True, "responseStatus": "accepted"},
            {"email": "boss@x.at", "displayName": "Boss", "organizer": True, "responseStatus": "maybe"},
            {"email": "room@x.at", "resource": True},
        ],
        attachments=[{"title": "brief.pdf", "fileUrl": "https://drive/x"}],
    )
    event = parse_event(raw, CAL)
    assert event is not None
    assert (event.description, event.recurring, event.own_reminders) == ("Bring the slides", True, True)
    assert [(a.name, a.response_status, a.organizer) for a in event.attendees] == [
        ("Boss", "needsAction", True),
        ("me@x.at", "accepted", False),
    ]
    assert event.attachments == ["brief.pdf"]


def test_split_event_id() -> None:
    assert split_event_id(f"{CAL}:e1") == (CAL, "e1")
    with pytest.raises(ValueError, match="Not a Google event id"):
        split_event_id("e1")


@respx.mock
def test_delete_one_event_or_its_series() -> None:
    client = GoogleCalendarClient(lambda: "t")
    one = respx.delete(f"{EVENTS_URL}/e1_20261209").mock(return_value=httpx.Response(204))
    client.delete(f"{CAL}:e1_20261209")
    assert one.called
    respx.get(f"{EVENTS_URL}/e1_20261209").mock(
        return_value=httpx.Response(200, json=timed(id="e1_20261209", recurringEventId="e1"))
    )
    series = respx.delete(f"{EVENTS_URL}/e1").mock(return_value=httpx.Response(204))
    respx.get(f"{EVENTS_URL}/e1").mock(
        return_value=httpx.Response(200, json=timed(recurrence=["RRULE:FREQ=DAILY"]))
    )
    client.delete(f"{CAL}:e1_20261209", scope="all")
    assert series.called


@respx.mock
def test_deleting_a_gone_event_is_fine() -> None:
    respx.delete(f"{EVENTS_URL}/e1").mock(return_value=httpx.Response(410))
    GoogleCalendarClient(lambda: "t").delete(f"{CAL}:e1")


def _opened(raw: dict[str, object]) -> Event:
    event = parse_event(raw, CAL)
    assert event is not None
    return event


def _form(event: Event, **change: object) -> NewEvent:
    """The edit form's result: the event with some fields changed."""
    alert = (event.reminders[0] if event.reminders else "none") if event.own_reminders else "default"
    form = {
        "calendar_id": event.calendar_id,
        "title": event.title,
        "location": event.location,
        "start": event.start,
        "end": event.end,
        "all_day": event.all_day,
        "time_zone": "Europe/Vienna",
        "notes": event.description,
        "alert": alert,
    }
    return NewEvent.model_validate({**form, **change})


@respx.mock
def test_update_sends_only_what_changed() -> None:
    raw = timed(
        etag='"v1"',
        reminders={
            "useDefault": False,
            "overrides": [
                {"method": "popup", "minutes": 10},
                {"method": "popup", "minutes": 60},
                {"method": "email", "minutes": 1440},
            ],
        },
    )
    respx.get(f"{EVENTS_URL}/e1").mock(return_value=httpx.Response(200, json=raw))
    route = respx.patch(f"{EVENTS_URL}/e1").mock(return_value=httpx.Response(200, json=raw))
    opened = _opened(raw)
    GoogleCalendarClient(lambda: "t").update(opened, _form(opened, title="New"))
    assert json.loads(route.calls[0].request.content) == {"summary": "New"}  # every reminder stays
    assert route.calls[0].request.headers["If-Match"] == '"v1"'


@respx.mock
def test_update_patches_and_clears() -> None:
    raw = timed(recurringEventId="s", reminders={"useDefault": False, "overrides": []})
    respx.get(f"{EVENTS_URL}/e1").mock(return_value=httpx.Response(200, json=raw))
    route = respx.patch(f"{EVENTS_URL}/e1").mock(return_value=httpx.Response(200, json=timed(summary="New")))
    new = NewEvent(
        calendar_id=CAL,
        title="New",
        start=date(2026, 12, 24),
        end=date(2026, 12, 25),
        all_day=True,
        recurrence=Repeat(freq="weekly"),
    )
    event = GoogleCalendarClient(lambda: "t").update(_opened(raw), new).event
    body = json.loads(route.calls[0].request.content)
    assert body["start"] == {"date": "2026-12-24", "dateTime": None, "timeZone": None}
    assert body["location"] == ""
    assert body["reminders"] == {"useDefault": True}
    assert "recurrence" not in body  # one occurrence of a series: its repetition stays
    assert event is not None
    assert event.title == "New"


@respx.mock
def test_an_edited_event_can_start_repeating() -> None:
    respx.get(f"{EVENTS_URL}/e1").mock(return_value=httpx.Response(200, json=timed()))
    route = respx.patch(f"{EVENTS_URL}/e1").mock(return_value=httpx.Response(200, json=timed()))
    opened = _opened(timed())
    GoogleCalendarClient(lambda: "t").update(opened, _form(opened, recurrence="weekly"))
    body = json.loads(route.calls[0].request.content)
    assert body["recurrence"] == ["RRULE:FREQ=WEEKLY"]
    assert body["start"]["timeZone"] == "Europe/Vienna"


@respx.mock
def test_update_moves_to_another_calendar_first() -> None:
    respx.get(f"{EVENTS_URL}/e1").mock(return_value=httpx.Response(200, json=timed(etag='"v1"')))
    move = respx.post(f"{EVENTS_URL}/e1/move").mock(return_value=httpx.Response(200, json=timed(etag='"v2"')))
    patch = respx.patch(f"{BASE_URL}/calendars/other/events/e1").mock(
        return_value=httpx.Response(200, json=timed())
    )
    opened = _opened(timed())
    form = _form(opened, calendar_id="other", title="x")
    event = GoogleCalendarClient(lambda: "t").update(opened, form).event
    assert move.calls[0].request.url.params["destination"] == "other"
    assert patch.calls[0].request.headers["If-Match"] == '"v2"'  # moving made a new version
    assert event is not None
    assert event.id == "other:e1"


@respx.mock
def test_an_event_field_changed_on_both_sides_is_a_conflict() -> None:
    respx.get(f"{EVENTS_URL}/e1").mock(return_value=httpx.Response(200, json=timed(summary="Theirs")))
    route = respx.patch(f"{EVENTS_URL}/e1").mock(return_value=httpx.Response(200, json=timed()))
    client, opened = GoogleCalendarClient(lambda: "t"), _opened(timed())
    with pytest.raises(Conflict, match="title"):
        client.update(opened, _form(opened, title="Mine"))
    assert not route.called
    client.update(opened, _form(opened, location="Gym 2"))  # different fields: both changes stay
    assert json.loads(route.calls[0].request.content) == {"location": "Gym 2"}


@respx.mock
@pytest.mark.parametrize("answer", [httpx.Response(404), httpx.Response(200, json=timed(status="cancelled"))])
def test_an_event_deleted_elsewhere_is_a_conflict(answer: httpx.Response) -> None:
    respx.get(f"{EVENTS_URL}/e1").mock(return_value=answer)
    opened = _opened(timed())
    with pytest.raises(Conflict, match="deleted"):
        GoogleCalendarClient(lambda: "t").update(opened, _form(opened, title="Mine"))


@respx.mock
def test_a_change_during_the_save_is_a_conflict() -> None:
    respx.get(f"{EVENTS_URL}/e1").mock(return_value=httpx.Response(200, json=timed(etag='"v1"')))
    respx.patch(f"{EVENTS_URL}/e1").mock(return_value=httpx.Response(412))
    opened = _opened(timed())
    with pytest.raises(Conflict):
        GoogleCalendarClient(lambda: "t").update(opened, _form(opened, title="Mine"))
