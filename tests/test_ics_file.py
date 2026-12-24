from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from test_sync import Env
from wincal.bridge import Api
from wincal.models import NewEvent
from wincal.services.errors import ServiceError, ServiceUnavailable
from wincal.services.google_calendar import event_body
from wincal.services.ics_file import IcsFile, read_ics

VIENNA = ZoneInfo("Europe/Vienna")


def calendar(*events: str) -> str:
    blocks = "".join(f"BEGIN:VEVENT\n{e.strip()}\nEND:VEVENT\n" for e in events)
    return f"BEGIN:VCALENDAR\nVERSION:2.0\nPRODID:test\n{blocks}END:VCALENDAR\n".replace("\n", "\r\n")


def read(folder: Path, *events: str) -> IcsFile:
    path = folder / "file.ics"
    path.write_bytes(calendar(*events).encode())
    return read_ics(path, "Europe/Vienna")


EXAM = """
UID:1
SUMMARY:Exam
LOCATION:Room 1.07
DESCRIPTION:Bring a pen
DTSTART;TZID=Europe/Rome:20270112T090000
DTEND;TZID=Europe/Rome:20270112T103000
ATTENDEE:mailto:someone@example.com
"""


def test_a_timed_event(tmp_path: Path) -> None:
    found = read(tmp_path, EXAM)
    (event,) = found.events
    assert (found.name, found.skipped) == ("file.ics", 0)
    assert (event.title, event.location, event.notes) == ("Exam", "Room 1.07", "Bring a pen")
    assert event.start == datetime(2027, 1, 12, 9, tzinfo=ZoneInfo("Europe/Rome"))
    assert event.time_zone == "Europe/Rome"
    assert event.guests is None  # nobody gets an email


def test_all_day_floating_and_endless_events(tmp_path: Path) -> None:
    day, floating, moment = read(
        tmp_path,
        "UID:1\nSUMMARY:Trip\nDTSTART;VALUE=DATE:20270201\nDTEND;VALUE=DATE:20270204",
        "UID:2\nSUMMARY:Lunch\nDTSTART:20270201T120000\nDURATION:PT45M",
        "UID:3\nDTSTART:20270201T080000Z",
    ).events
    assert (day.all_day, day.start, day.end) == (True, date(2027, 2, 1), date(2027, 2, 4))
    assert floating.start == datetime(2027, 2, 1, 12, tzinfo=VIENNA)
    assert floating.end == datetime(2027, 2, 1, 12, 45, tzinfo=VIENNA)
    assert moment.title == "(No title)"
    assert moment.end > moment.start


def test_a_series_keeps_its_rule_and_its_exceptions(tmp_path: Path) -> None:
    series, moved = read(
        tmp_path,
        "UID:1\nSUMMARY:Class\nDTSTART;TZID=Europe/Vienna:20270111T100000\n"
        "DTEND;TZID=Europe/Vienna:20270111T110000\nRRULE:FREQ=WEEKLY;BYDAY=MO,WE;COUNT=10\n"
        "EXDATE;TZID=Europe/Vienna:20270113T100000",
        "UID:1\nSUMMARY:Class (moved)\nRECURRENCE-ID;TZID=Europe/Vienna:20270118T100000\n"
        "DTSTART;TZID=Europe/Vienna:20270119T100000\nDTEND;TZID=Europe/Vienna:20270119T110000",
    ).events
    rule, left_out = event_body(series)["recurrence"]
    assert rule.startswith("RRULE:FREQ=WEEKLY")
    assert "COUNT=10" in rule
    assert left_out == "EXDATE:20270113T090000Z,20270118T090000Z"
    assert "recurrence" not in event_body(moved)


def test_all_day_exceptions_are_days(tmp_path: Path) -> None:
    (event,) = read(
        tmp_path, "UID:1\nDTSTART;VALUE=DATE:20270111\nRRULE:FREQ=DAILY;COUNT=5\nEXDATE;VALUE=DATE:20270112"
    ).events
    assert event.rules[1] == "EXDATE;VALUE=DATE:20270112"


def test_cancelled_events_are_left_out_and_broken_ones_counted(tmp_path: Path) -> None:
    found = read(tmp_path, EXAM, EXAM + "STATUS:CANCELLED", "UID:9\nSUMMARY:No start")
    assert (len(found.events), found.skipped) == (1, 1)


def test_other_files_are_refused(tmp_path: Path) -> None:
    path = tmp_path / "photo.ics"
    path.write_bytes(b"\x89PNG")
    with pytest.raises(ServiceError, match=r"photo\.ics is not a valid iCal calendar"):
        read_ics(path, "Europe/Vienna")
    with pytest.raises(ServiceError, match="could not be opened"):
        read_ics(tmp_path / "gone.ics", "Europe/Vienna")


def make_api(env: Env, path: Path | None) -> Api:
    return Api(env.sync, env.sync._google_auth, opened_file=lambda: path)


def test_only_the_chosen_events_are_added(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    env = Env(tmp_path)
    path = tmp_path / "file.ics"
    path.write_bytes(calendar(EXAM, EXAM.replace("Exam", "Retake"), EXAM.replace("Exam", "Party")).encode())
    api = make_api(env, path)
    shown = api.read_calendar_file("Europe/Vienna")
    assert shown is not None
    assert [e["title"] for e in shown["events"]] == ["Exam", "Retake", "Party"]
    made: list[NewEvent] = []

    def create(new: NewEvent) -> None:
        if len(made) == 1:
            raise ServiceUnavailable("No connection")
        made.append(new)

    monkeypatch.setattr(env.sync, "create_event", create)
    assert api.import_events(shown["id"], "cal", [2, 0]) == {"added": [0], "problem": "No connection"}
    assert (made[0].title, made[0].calendar_id) == ("Exam", "cal")
    for file_id, places in (("other", [0]), (shown["id"], []), (shown["id"], [3]), (shown["id"], [-1])):
        with pytest.raises(ValueError, match=r"file again|at least one"):
            api.import_events(file_id, "cal", places)


def test_no_file_was_opened(tmp_path: Path) -> None:
    assert make_api(Env(tmp_path), None).read_calendar_file("Europe/Vienna") is None
