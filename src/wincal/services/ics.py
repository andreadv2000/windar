"""Read-only calendars from an iCal (.ics) link, e.g. a university timetable or a shared calendar.

The list of feeds (id, name, color) is a JSON file; the links themselves often carry a private
token, so they are kept in Credential Manager like the other secrets.
"""

import json
import logging
import threading
import uuid
from collections.abc import Iterable
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Literal, cast
from urllib.parse import urlsplit, urlunsplit

import httpx
import icalendar
import recurring_ical_events
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError
from pydantic.alias_generators import to_camel

from ..models import Calendar, Event
from .errors import ServiceError
from .google_calendar import local_midnight
from .http import TIMEOUT, send
from .secrets import SecretStore

log = logging.getLogger(__name__)

MAX_BYTES = 10 * 1024 * 1024
CALENDAR_PREFIX = "ics:"
_SECRET_PREFIX = "ics_url:"  # noqa: S105 (key name, not a secret)


FeedService = Literal["outlook", "icloud", "moodle", "link"]


class IcsFeed(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, frozen=True)

    id: str
    name: str = Field(min_length=1, max_length=100)
    color: str = Field(pattern=r"^#[0-9a-fA-F]{6}$")
    service: FeedService = "link"  # which guide it was added from; links from before have none

    @property
    def calendar(self) -> Calendar:
        return Calendar(id=CALENDAR_PREFIX + self.id, name=self.name, color=self.color, can_write=False)


_FEEDS = TypeAdapter(list[IcsFeed])


def normalize_url(url: str) -> str:
    """webcal:// links (what most "subscribe" buttons give) are plain https."""
    url = url.strip()
    parts = urlsplit(url)
    scheme = parts.scheme.lower()
    if scheme in ("webcal", "webcals"):
        parts = parts._replace(scheme="https")
    elif scheme not in ("http", "https"):
        raise ServiceError("Use an http(s) or webcal link")
    if not parts.netloc:
        raise ServiceError("This link has no host")
    return urlunsplit(parts)


def _when(value: date | datetime) -> date | datetime:
    if isinstance(value, datetime):
        return value.astimezone()  # floating (naive) times are read as local time
    return value


def parse_events(data: bytes, feed: IcsFeed, start: date, end: date) -> list[Event]:
    """Events of the feed overlapping [start, end) local days, repeating events expanded."""
    try:
        calendar = icalendar.Calendar.from_ical(data)
        occurrences: Iterable[Any] = recurring_ical_events.of(calendar).between(
            local_midnight(start), local_midnight(end)
        )
    except Exception as exc:
        raise ServiceError(f"{feed.name} is not a valid iCal calendar") from exc
    events: list[Event] = []
    for item in occurrences:
        try:
            event = _parse_one(item, feed)
        except (KeyError, TypeError, ValueError):
            log.warning("Skipping an event of a linked calendar that could not be read", exc_info=True)
            continue
        if event is not None:
            events.append(event)
    return events


def _parse_one(item: Any, feed: IcsFeed) -> Event | None:  # noqa: ANN401 (icalendar components are untyped)
    if item.name != "VEVENT" or str(item.get("STATUS", "")).upper() == "CANCELLED":
        return None
    start = _when(item["DTSTART"].dt)
    if "DTEND" in item:
        end = _when(item["DTEND"].dt)
    elif "DURATION" in item:
        end = start + item["DURATION"].dt
    else:
        end = start + timedelta(days=1) if not isinstance(start, datetime) else start
    all_day = not isinstance(start, datetime)
    if all_day and isinstance(end, datetime):
        end = end.date()
    location = str(item.get("LOCATION", "")).strip() or None
    return Event(
        id=f"{CALENDAR_PREFIX}{feed.id}:{item.get('UID', '')}:{start.isoformat()}",
        calendar_id=feed.calendar.id,
        title=str(item.get("SUMMARY", "")).strip() or "(No title)",
        location=location,
        start=start,
        end=end,
        all_day=all_day,
    )


class IcsService:
    """Thread-safe store of the feeds plus their download."""

    def __init__(self, path: Path, secrets: SecretStore, http: httpx.Client | None = None) -> None:
        self._path = path
        self._secrets = secrets
        self._http = http or httpx.Client(timeout=TIMEOUT, follow_redirects=True)
        self._lock = threading.Lock()

    def close_connection(self) -> None:
        self._http.close()

    def feeds(self) -> list[IcsFeed]:
        with self._lock:
            return self._read()

    def _read(self) -> list[IcsFeed]:
        try:
            return _FEEDS.validate_json(self._path.read_bytes())
        except FileNotFoundError:
            return []
        except (OSError, ValidationError):
            log.warning("Ignoring unreadable %s", self._path)
            return []

    def _write(self, feeds: list[IcsFeed]) -> None:
        self._path.write_text(json.dumps([f.model_dump(by_alias=True) for f in feeds], indent=2), "utf-8")

    def download(self, url: str) -> bytes:
        response = send(self._http, "GET", url, headers={"Accept": "text/calendar, */*"})
        if len(response.content) > MAX_BYTES:
            raise ServiceError("This calendar is too large")
        return response.content

    def add(self, name: str, url: str, color: str, service: str = "link") -> IcsFeed:
        """Check that the link serves a calendar, then remember it."""
        link = normalize_url(url)
        feed = IcsFeed(
            id=uuid.uuid4().hex[:12],
            name=name.strip(),
            color=color,
            service=cast(FeedService, service),  # checked by the model
        )
        data = self.download(link)
        today = datetime.now().astimezone().date()
        parse_events(data, feed, today, today + timedelta(days=1))  # raises if it is not iCal
        with self._lock:
            self._secrets.set(_SECRET_PREFIX + feed.id, link)
            self._write([*self._read(), feed])
        return feed

    def remove(self, feed_id: str) -> None:
        with self._lock:
            self._write([f for f in self._read() if f.id != feed_id])
            self._secrets.delete(_SECRET_PREFIX + feed_id)

    def events(self, feed: IcsFeed, start: date, end: date) -> list[Event]:
        """Raises ServiceUnavailable (network) or ServiceError (bad link or content)."""
        url = self._secrets.get(_SECRET_PREFIX + feed.id)
        if url is None:
            raise ServiceError(f"The link of {feed.name} is missing: add it again")
        return parse_events(self.download(url), feed, start, end)
