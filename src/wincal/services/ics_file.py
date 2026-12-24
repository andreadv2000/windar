"""Reading an .ics file someone sent, to add its events to a calendar of the user's, and writing one."""

import logging
import uuid
from collections import defaultdict
from collections.abc import Iterable
from datetime import UTC, date, datetime, timedelta, tzinfo
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import icalendar
from pydantic import ValidationError

from ..models import Event, NewEvent, WireModel
from .errors import ServiceError
from .ics import MAX_BYTES

log = logging.getLogger(__name__)

MAX_EVENTS = 500
_MAX_TITLE, _MAX_PLACE, _MAX_NOTES = 1024, 1024, 8192


class IcsFile(WireModel):
    name: str
    """Of the file."""
    events: list[NewEvent]
    skipped: int = 0
    """Events that could not be read, or that Google Calendar cannot hold."""


def read_ics(path: Path, time_zone: str) -> IcsFile:
    """`time_zone`: the user's, for times that name none or one that is not known.
    The events have no calendar yet (calendar_id "-"), no guests and no alerts of their own."""
    try:
        if path.stat().st_size > MAX_BYTES:
            raise ServiceError("This calendar is too large")
        calendars = icalendar.Calendar.from_ical(path.read_bytes(), multiple=True)
    except OSError as exc:
        raise ServiceError(f"{path.name} could not be opened") from exc
    except ValueError as exc:
        raise ServiceError(f"{path.name} is not a valid iCal calendar") from exc
    items: list[Any] = [item for calendar in calendars for item in calendar.walk("VEVENT")]
    if len(items) > MAX_EVENTS:
        raise ServiceError(
            f"{path.name} has more than {MAX_EVENTS} events: add it as a calendar link instead"
        )
    # A changed occurrence is an event of its own, taken out of its series.
    moved: dict[str, list[date]] = defaultdict(list)
    for item in items:
        if "RECURRENCE-ID" in item:
            moved[str(item.get("UID", ""))].append(item["RECURRENCE-ID"].dt)
    local = ZoneInfo(time_zone)
    events, skipped = [], 0
    for item in items:
        if str(item.get("STATUS", "")).upper() == "CANCELLED":
            continue
        try:
            series = "RECURRENCE-ID" not in item
            events.append(_event(item, local, moved[str(item.get("UID", ""))] if series else []))
        except (KeyError, TypeError, ValueError, AttributeError, ValidationError):
            log.warning("Skipping an event of a file that could not be read", exc_info=True)
            skipped += 1
    return IcsFile(name=path.name, events=events, skipped=skipped)


def write_ics(events: Iterable[Event], now: datetime) -> bytes:
    """Each event as it is on its day: the occurrences of a series are events of their own."""
    calendar = icalendar.Calendar()
    calendar.add("prodid", "-//Windar//Windar//EN")
    calendar.add("version", "2.0")
    for event in events:
        item = icalendar.Event()
        item.add("uid", f"{uuid.uuid5(uuid.NAMESPACE_URL, event.id)}@windar")  # not the calendar's address
        item.add("dtstamp", now.astimezone(UTC))
        for name, value in (("dtstart", event.start), ("dtend", event.end)):
            item.add(name, value.astimezone(UTC) if isinstance(value, datetime) else value)
        item.add("summary", event.title)
        if event.location:
            item.add("location", event.location)
        if event.description:
            item.add("description", event.description)
        if event.meeting_link:
            item.add("url", event.meeting_link)
        calendar.add_component(item)
    return bytes(calendar.to_ical())


def _zone_name(value: date, local: ZoneInfo) -> str:
    """A zone Google knows: a file may define zones of its own."""
    key = getattr(value.tzinfo, "key", None) if isinstance(value, datetime) else None
    try:
        return ZoneInfo(key).key if key else local.key
    except (ZoneInfoNotFoundError, ValueError):
        return local.key


def _moment[D: date](value: D, local: tzinfo) -> D:
    return value.replace(tzinfo=local) if isinstance(value, datetime) and value.tzinfo is None else value


def _event(item: Any, local: ZoneInfo, moved: list[date]) -> NewEvent:  # noqa: ANN401 (untyped library)
    start = _moment(item["DTSTART"].dt, local)
    all_day = not isinstance(start, datetime)
    if "DTEND" in item:
        end = _moment(item["DTEND"].dt, local)
    elif "DURATION" in item:
        end = start + item["DURATION"].dt
    else:
        end = start + (timedelta(days=1) if all_day else timedelta(hours=1))
    if all_day and isinstance(end, datetime):
        end = end.date()
    if end <= start:  # Google needs some length
        end = start + (timedelta(days=1) if all_day else timedelta(minutes=30))
    zone = _zone_name(start, local)
    if isinstance(start, datetime) and isinstance(end, datetime):
        start, end = start.astimezone(ZoneInfo(zone)), end.astimezone(ZoneInfo(zone))
    return NewEvent(
        calendar_id="-",
        title=str(item.get("SUMMARY", "")).strip()[:_MAX_TITLE] or "(No title)",
        location=str(item.get("LOCATION", "")).strip()[:_MAX_PLACE] or None,
        notes=str(item.get("DESCRIPTION", "")).strip()[:_MAX_NOTES] or None,
        start=start,
        end=end,
        all_day=all_day,
        time_zone=zone,
        notify_guests=False,
        rules=_rules(item, all_day, local, moved),
    )


def _rules(item: Any, all_day: bool, local: ZoneInfo, moved: list[date]) -> list[str]:  # noqa: ANN401
    """The repetition, as Google takes it: the file's rules, and the days left out or added, in UTC."""
    lines = [f"RRULE:{rule.to_ical().decode()}" for rule in _all(item, "RRULE")]
    if not lines:
        return []

    def dates(values: list[date]) -> str:
        if all_day:
            return ";VALUE=DATE:" + ",".join(v.strftime("%Y%m%d") for v in values)
        moments = [_moment(v, local).astimezone(UTC) for v in values if isinstance(v, datetime)]
        return ":" + ",".join(m.strftime("%Y%m%dT%H%M%SZ") for m in moments)

    left_out = [d.dt for group in _all(item, "EXDATE") for d in group.dts] + moved
    added = [d.dt for group in _all(item, "RDATE") for d in group.dts]
    for name, values in (("EXDATE", left_out), ("RDATE", added)):
        if values:
            lines.append(name + dates(values))
    return lines


def _all(item: Any, name: str) -> list[Any]:  # noqa: ANN401
    value = item.get(name)
    return [] if value is None else value if isinstance(value, list) else [value]
