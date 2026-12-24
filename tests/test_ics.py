from datetime import UTC, date, datetime
from pathlib import Path

import httpx
import pytest
import respx

from wincal.cache import Cache
from wincal.config import AppConfig
from wincal.services.errors import ServiceError
from wincal.services.google_auth import GoogleAuth
from wincal.services.ics import IcsFeed, IcsService, normalize_url, parse_events
from wincal.services.secrets import MemoryStore
from wincal.sync import SyncService

FEED = IcsFeed(id="f1", name="Uni", color="#3366ff")
ICS = b"""BEGIN:VCALENDAR
VERSION:2.0
PRODID:-//test//EN
BEGIN:VEVENT
UID:lecture
DTSTART:20261201T090000Z
DTEND:20261201T103000Z
RRULE:FREQ=WEEKLY;COUNT=3
SUMMARY:ML Lecture
LOCATION:Room 12
END:VEVENT
BEGIN:VEVENT
UID:holiday
DTSTART;VALUE=DATE:20261208
SUMMARY:Holiday
END:VEVENT
BEGIN:VEVENT
UID:gone
DTSTART:20261210T090000Z
DTEND:20261210T100000Z
STATUS:CANCELLED
SUMMARY:Cancelled
END:VEVENT
END:VCALENDAR
"""


def test_parse_expands_repeats_and_skips_cancelled() -> None:
    events = parse_events(ICS, FEED, date(2026, 12, 1), date(2027, 1, 1))
    lectures = [e for e in events if e.title == "ML Lecture"]
    assert len(lectures) == 3
    assert lectures[1].start == datetime(2026, 12, 8, 9, tzinfo=UTC)
    assert lectures[0].calendar_id == "ics:f1"
    assert lectures[0].location == "Room 12"
    holiday = next(e for e in events if e.title == "Holiday")
    assert (holiday.all_day, holiday.start, holiday.end) == (True, date(2026, 12, 8), date(2026, 12, 9))
    assert all(e.title != "Cancelled" for e in events)
    assert len({e.id for e in events}) == len(events)


def test_not_ical_is_an_error() -> None:
    with pytest.raises(ServiceError, match="not a valid iCal"):
        parse_events(b"<html>login</html>", FEED, date(2026, 12, 1), date(2027, 1, 1))


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("webcal://example.com/cal.ics", "https://example.com/cal.ics"),
        (" https://example.com/a.ics ", "https://example.com/a.ics"),
    ],
)
def test_normalize_url(url: str, expected: str) -> None:
    assert normalize_url(url) == expected


@pytest.mark.parametrize("url", ["file:///C:/x.ics", "ftp://example.com/x", "https://"])
def test_bad_links_are_refused(url: str) -> None:
    with pytest.raises(ServiceError):
        normalize_url(url)


@respx.mock
def test_add_keeps_the_link_secret_and_feeds_sync(tmp_path: Path) -> None:
    route = respx.get("https://example.com/uni.ics").mock(return_value=httpx.Response(200, content=ICS))
    secrets = MemoryStore()
    ics = IcsService(tmp_path / "links.json", secrets)
    feed = ics.add("Uni", "webcal://example.com/uni.ics", "#3366ff", "moodle")
    assert [f.service for f in ics.feeds()] == ["moodle"]
    assert "example.com" not in (tmp_path / "links.json").read_text()
    assert list(secrets.values.values()) == ["https://example.com/uni.ics"]

    sync = SyncService(
        AppConfig(google_enabled=False, todoist_enabled=False),
        Cache(tmp_path / "c.sqlite3"),
        secrets,
        GoogleAuth(tmp_path / "client_secret.json", secrets),
        ics=ics,
    )
    snapshot = sync.load(date(2026, 12, 1), date(2027, 1, 1))
    assert [c.id for c in snapshot.calendars] == [f"ics:{feed.id}"]
    assert snapshot.calendars[0].can_write is False
    assert len(snapshot.events) == 4

    route.mock(side_effect=httpx.ConnectError("offline"))
    again = sync.load(date(2026, 12, 1), date(2027, 1, 1), force=True)
    assert len(again.events) == 4  # the last known events stay
    assert again.status.offline

    ics.remove(feed.id)
    assert ics.feeds() == []
    assert secrets.values == {}


def test_links_from_before_the_guides_still_load(tmp_path: Path) -> None:
    path = tmp_path / "links.json"
    path.write_text('[{"id": "f1", "name": "Uni", "color": "#3366ff"}]')
    assert [f.service for f in IcsService(path, MemoryStore()).feeds()] == ["link"]
