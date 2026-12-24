"""Google Calendar API v3: calendars, events in a time range, search, creating, changing, answering and
deleting events, one occurrence or a whole series. Every change also says how to take it back."""

import logging
import uuid
from collections import deque
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, time
from typing import Any, cast, get_args
from urllib.parse import quote
from zoneinfo import ZoneInfo

import httpx

from ..models import Answer, Attendee, Calendar, Event, NewEvent, Repeat, ResponseStatus, Scope, SeriesInfo
from . import journal, recurrence
from .errors import (
    AlreadyExists,
    Conflict,
    Forbidden,
    NotFound,
    ServiceError,
    ServiceUnavailable,
    check_conflict,
)
from .event_api import Busy, EventApi, Raw
from .http import TIMEOUT, json_body, parse_each, send
from .meetings import find_link, is_meeting
from .steps import Step, Steps

log = logging.getLogger(__name__)

BASE_URL = "https://www.googleapis.com/calendar/v3"
PAGE_SIZE = 2500  # API maximum for events.list
WRITE_ROLES = {"owner", "writer"}
_STATUSES: tuple[str, ...] = get_args(ResponseStatus)


def parse_calendar(raw: dict[str, Any]) -> Calendar:
    return Calendar(
        id=raw["id"],
        name=raw.get("summaryOverride") or raw.get("summary") or raw["id"],
        color=raw.get("backgroundColor", "#8e8e93"),
        can_write=raw.get("accessRole") in WRITE_ROLES,
        default_reminders=_popup_minutes(raw.get("defaultReminders")),
    )


def _popup_minutes(reminders: object) -> list[int]:
    """Minutes of the on-screen ('popup') reminders; email reminders are Google's to send."""
    if not isinstance(reminders, list):
        return []
    found = {
        int(r["minutes"])
        for r in reminders
        if isinstance(r, dict) and r.get("method") == "popup" and isinstance(r.get("minutes"), int)
    }
    return sorted(found)


def _when(value: dict[str, Any]) -> date | datetime:
    if "date" in value:
        return date.fromisoformat(value["date"])
    return datetime.fromisoformat(value["dateTime"]).astimezone()


def parse_event(raw: dict[str, Any], calendar_id: str, calendar: Calendar | None = None) -> Event | None:
    if raw.get("status") == "cancelled":
        return None
    me = next((a for a in raw.get("attendees", []) if a.get("self")), None)
    status = me.get("responseStatus", "accepted") if me else "accepted"
    if status == "declined":
        return None  # hidden, like Google Calendar's default
    start = _when(raw["start"])
    return Event(
        id=f"{calendar_id}:{raw['id']}",
        calendar_id=calendar_id,
        title=raw.get("summary") or "(No title)",
        location=raw.get("location") or None,
        start=start,
        end=_when(raw["end"]),
        all_day=not isinstance(start, datetime),
        response_status=cast("ResponseStatus", status if status in _STATUSES else "accepted"),
        reminders=_event_reminders(raw.get("reminders"), calendar),
        link=_web_link(raw.get("htmlLink")),
        calendar_name=calendar.name if calendar else None,
        description=raw.get("description") or None,
        recurring=bool(raw.get("recurringEventId")),
        own_reminders=_own_reminders(raw.get("reminders")),
        attendees=_attendees(raw.get("attendees")),
        attachments=[
            str(a["title"]) for a in raw.get("attachments", []) if isinstance(a, dict) and a.get("title")
        ],
        series_id=raw.get("recurringEventId"),
        can_modify=_can_modify(raw),
        meet=_has_conference(raw),
        meeting_link=_conference_link(raw) or find_link(raw.get("location"), raw.get("description")),
        color_id=str(raw["colorId"]) if raw.get("colorId") else None,
    )


def _can_modify(raw: dict[str, Any]) -> bool:
    organizer = raw.get("organizer")
    if not isinstance(organizer, dict) or organizer.get("self") or raw.get("guestsCanModify"):
        return True
    return not any(isinstance(a, dict) and a.get("self") for a in raw.get("attendees") or [])


def _has_conference(raw: dict[str, Any]) -> bool:
    return bool(raw.get("hangoutLink") or raw.get("conferenceData"))


def _conference_link(raw: dict[str, Any]) -> str | None:
    conference = raw.get("conferenceData")
    points = conference.get("entryPoints") or [] if isinstance(conference, dict) else []
    videos = [p.get("uri") for p in points if isinstance(p, dict) and p.get("entryPointType") == "video"]
    links = [u for u in [raw.get("hangoutLink"), *videos] if isinstance(u, str) and is_meeting(u)]
    return links[0] if links else None


def _status(value: object, fallback: ResponseStatus) -> ResponseStatus:
    return cast("ResponseStatus", value) if value in _STATUSES else fallback


def _own_reminders(raw: object) -> bool:
    return isinstance(raw, dict) and not raw.get("useDefault", True)


def _attendees(raw: object) -> list[Attendee]:
    """Guests, organizer first. Resources (rooms) are left out."""
    if not isinstance(raw, list):
        return []
    found = [
        Attendee(
            name=str(a.get("displayName") or a.get("email") or "?"),
            response_status=_status(a.get("responseStatus"), "needsAction"),
            organizer=bool(a.get("organizer")),
            email=str(a["email"]) if a.get("email") else None,
            me=bool(a.get("self")),
        )
        for a in raw
        if isinstance(a, dict) and not a.get("resource")
    ]
    return sorted(found, key=lambda a: not a.organizer)


def split_event_id(event_id: str) -> tuple[str, str]:
    """'<calendarId>:<googleEventId>' -> both parts. Google event ids have no ':'."""
    calendar_id, sep, google_id = event_id.rpartition(":")
    if not sep or not calendar_id or not google_id:
        raise ValueError(f"Not a Google event id: {event_id!r}")
    return calendar_id, google_id


def _web_link(value: object) -> str | None:
    """Only Google's own https pages: the UI opens this in the browser."""
    if isinstance(value, str) and value.startswith("https://www.google.com/calendar/"):
        return value
    return None


def _event_reminders(raw: object, calendar: Calendar | None) -> list[int]:
    """An event's own reminders, or its calendar's default ones (Google's default when absent)."""
    if isinstance(raw, dict) and not raw.get("useDefault", True):
        return _popup_minutes(raw.get("overrides"))
    return list(calendar.default_reminders) if calendar else []


def _rfc3339(moment: datetime) -> str:
    return moment.isoformat(timespec="seconds")


def local_midnight(day: date) -> datetime:
    return datetime.combine(day, time()).astimezone()


def event_body(new: NewEvent, *, patch: bool = False) -> dict[str, Any]:
    """The events.insert body. Timed events carry the time zone, which recurring events require.

    `patch`: an events.patch body for an existing event. It clears what the change leaves out
    (a timed event that becomes all-day loses its time, emptied location and notes) and sets the
    calendar's default reminders for the "default" alert, which a new event gets by itself."""

    def when(value: date | datetime) -> dict[str, str | None]:
        if not isinstance(value, datetime):
            return {"date": value.isoformat(), **({"dateTime": None, "timeZone": None} if patch else {})}
        cleared: dict[str, None] = {"date": None} if patch else {}
        if new.time_zone:
            local = value.astimezone(ZoneInfo(new.time_zone)).replace(tzinfo=None)
            return {"dateTime": local.isoformat(timespec="seconds"), "timeZone": new.time_zone, **cleared}
        return {"dateTime": _rfc3339(value.astimezone()), **cleared}

    body: dict[str, Any] = {"summary": new.title, "start": when(new.start), "end": when(new.end)}
    if new.location:
        body["location"] = new.location
    if new.notes:
        body["description"] = new.notes
    if new.color_id or (patch and new.color_id is not None):
        body["colorId"] = new.color_id or None
    if new.recurrence:
        body["recurrence"] = [_new_rule(new, new.recurrence)]
    elif new.rules and not patch:
        body["recurrence"] = new.rules
    if new.guests and not patch:
        body["attendees"] = [{"email": email} for email in new.guests]
    if new.meet and not patch:
        body["conferenceData"] = _new_meet()
    if patch:
        body.setdefault("location", "")
        body.setdefault("description", "")
        if new.alert == "default":
            body["reminders"] = {"useDefault": True}
    if new.alert == "none":
        body["reminders"] = {"useDefault": False, "overrides": []}
    elif new.alert != "default":
        body["reminders"] = {"useDefault": False, "overrides": [{"method": "popup", "minutes": new.alert}]}
    return body


def _new_meet() -> dict[str, Any]:
    kind = {"type": "hangoutsMeet"}
    return {"createRequest": {"requestId": uuid.uuid4().hex, "conferenceSolutionKey": kind}}


def _new_rule(new: NewEvent, repeat: Repeat) -> str:
    first = _wall_clock(new.start, _zone(new))
    return recurrence.to_rule(repeat, first.date(), None if new.all_day else _zone(new))


def _zone(new: NewEvent) -> ZoneInfo:
    return ZoneInfo(new.time_zone or "UTC")


def _wall_clock(value: date | datetime, zone: ZoneInfo) -> datetime:
    """The time on the clock in `zone`; midnight for a plain day."""
    if isinstance(value, datetime):
        return value.astimezone(zone).replace(tzinfo=None)
    return datetime.combine(value, time())


def _aligned(new: NewEvent) -> NewEvent:
    """A series starts on a day it repeats on: 'every Monday' made on a Thursday starts next Monday."""
    if not new.recurrence:
        return new
    day = _wall_clock(new.start, _zone(new)).date()
    wait = recurrence.first_day(new.recurrence, day) - day
    if not wait:
        return new
    zone = _zone(new)

    def later(value: date | datetime) -> date | datetime:
        if isinstance(value, datetime):
            return (_wall_clock(value, zone) + wait).replace(tzinfo=zone)
        return value + wait

    return new.model_copy(update={"start": later(new.start), "end": later(new.end)})


def _minute(value: date | datetime) -> date | datetime:
    """The form has no seconds."""
    return value.replace(second=0, microsecond=0) if isinstance(value, datetime) else value


def _event_fields(event: Event) -> dict[str, object]:
    """What the edit form shows of an event, by the name the user knows it by. Like the form, the alert
    is the first of the event's own reminders."""
    alert = (event.reminders[0] if event.reminders else "none") if event.own_reminders else "default"
    return {
        "title": event.title.strip(),
        "place": (event.location or "").strip(),
        "notes": (event.description or "").strip(),
        "time": (_minute(event.start), _minute(event.end)),
        "alert": alert,
        "guests": _guests(event),
        "video call": event.meet,
        "color": event.color_id or "",
    }


def _guests(event: Event) -> set[str]:
    """The invited addresses, as the form lists them: without the user and the organizer."""
    return {a.email.lower() for a in event.attendees if a.email and not a.me and not a.organizer}


def _new_fields(new: NewEvent, before: dict[str, object]) -> dict[str, object]:
    """The form's side. Guests and the video call stay as they were when the form does not give them."""
    return {
        "title": new.title.strip(),
        "place": (new.location or "").strip(),
        "notes": (new.notes or "").strip(),
        "time": (_minute(new.start), _minute(new.end)),
        "alert": new.alert,
        "guests": before["guests"] if new.guests is None else {g.lower() for g in new.guests},
        "video call": before["video call"] if new.meet is None else new.meet,
        "color": before["color"] if new.color_id is None else new.color_id,
    }


_BODY_KEYS = {
    "title": ("summary",),
    "place": ("location",),
    "notes": ("description",),
    "time": ("start", "end"),
    "alert": ("reminders",),
    "color": ("colorId",),
}
# What a new series made from an old one ("this and following") takes along.
_COPIED = (
    "summary",
    "location",
    "description",
    "colorId",
    "attendees",
    "reminders",
    "attachments",
    "conferenceData",
    "extendedProperties",
    "guestsCanInviteOthers",
    "guestsCanModify",
    "guestsCanSeeOtherGuests",
    "transparency",
    "visibility",
)
_CHANGED_SINCE = "This event changed again after that, so it cannot be undone."
_NOT_YOURS = "Only the organizer of this event can change it."
NO_FREE_BUSY = "To see when guests are free, disconnect Google Calendar and connect it again."
FREE_BUSY_MAX = 50  # API maximum of calendars in one question
SEARCH_LIMIT = 60
"""Most events a search returns per calendar and direction (past, coming)."""
_SEARCH_PAGES = 6


@dataclass(frozen=True)
class Saved:
    """A finished change: the event as it is now (None for a series: load it again) and how to undo it."""

    event: Event | None
    undo: Steps = field(default_factory=list)


def _attendees_body(raw: dict[str, Any], guests: set[str]) -> list[dict[str, Any]]:
    """The guest list with exactly `guests`, keeping their answers, the user, the organizer and rooms."""
    current = [a for a in raw.get("attendees") or [] if isinstance(a, dict)]

    def stays(a: dict[str, Any]) -> bool:
        fixed = a.get("self") or a.get("organizer") or a.get("resource")
        return bool(fixed) or str(a.get("email", "")).lower() in guests

    known = {str(a.get("email", "")).lower() for a in current}
    return [*filter(stays, current), *({"email": g} for g in sorted(guests - known))]


def _raw_value(raw: dict[str, Any], key: str) -> Any:  # noqa: ANN401 (JSON)
    """A field in the form a patch takes to set it back to what it is in `raw`."""
    value = raw.get(key)
    if key in ("start", "end"):
        return {name: (value or {}).get(name) for name in ("date", "dateTime", "timeZone")}
    if key in ("attendees", "recurrence", "attachments"):
        return value or []
    if key == "reminders":
        return {"useDefault": True} if not value or value.get("useDefault", True) else value
    return value if value is not None or key in ("conferenceData", "colorId") else ""


def _comparable(value: Any, key: str) -> object:  # noqa: ANN401 (JSON)
    """What counts when checking that a field is still as it was left."""
    if key in ("start", "end"):
        return _when({k: v for k, v in value.items() if v})
    if key == "attendees":
        return sorted((str(a.get("email")), str(a.get("responseStatus", "needsAction"))) for a in value)
    if key == "conferenceData":
        return bool(value)
    return value


def _same(key: str, a: Any, b: Any) -> bool:  # noqa: ANN401 (JSON)
    return _comparable(a, key) == _comparable(b, key)


def _raw_when(value: datetime, zone: str, *, all_day: bool, patch: bool) -> dict[str, str | None]:
    if all_day:
        return {"date": value.date().isoformat(), **({"dateTime": None, "timeZone": None} if patch else {})}
    when = {"dateTime": value.isoformat(timespec="seconds"), "timeZone": zone}
    return {**when, **({"date": None} if patch else {})}


@dataclass(frozen=True)
class _Series:
    """A repeating event as Google holds it, with its times as wall-clock times in its zone."""

    raw: dict[str, Any]

    @property
    def id(self) -> str:
        return str(self.raw["id"])

    @property
    def all_day(self) -> bool:
        return "date" in self.raw["start"] and bool(self.raw["start"]["date"])

    @property
    def zone_name(self) -> str:
        return str(self.raw["start"].get("timeZone") or "UTC")

    @property
    def zone(self) -> ZoneInfo:
        return ZoneInfo(self.zone_name)

    @property
    def rule_zone(self) -> ZoneInfo | None:
        return None if self.all_day else self.zone

    @property
    def start(self) -> datetime:
        return _wall_clock(_when(self.raw["start"]), self.zone)

    @property
    def end(self) -> datetime:
        return _wall_clock(_when(self.raw["end"]), self.zone)

    @property
    def lines(self) -> list[str]:
        return [str(line) for line in self.raw.get("recurrence") or []]

    @property
    def rule(self) -> str:
        rule = recurrence.rule_of(self.lines)
        if rule is None:
            raise ServiceError("This event no longer repeats. Close this form and open it again.")
        return rule

    @property
    def repeat(self) -> Repeat | None:
        return recurrence.from_rule(self.rule, self.start.date(), self.rule_zone, self.start.time())


@dataclass(frozen=True)
class _Times:
    """New times of a series (or of its rest), as wall-clock times."""

    start: datetime
    end: datetime
    zone: str
    all_day: bool
    moved_from: date
    moved_to: date
    """The day the changed occurrence was on, and is on now."""


def _series_times(series: _Series, at: datetime, original: Event, new: NewEvent) -> _Times:
    """Move the occurrence starting `at` the way the user moved the one they changed."""
    zone_name = series.zone_name if not series.all_day else (new.time_zone or "UTC")
    zone = ZoneInfo(zone_name)
    old_start, old_end = _wall_clock(original.start, zone), _wall_clock(original.end, zone)
    new_start, new_end = _wall_clock(new.start, zone), _wall_clock(new.end, zone)
    if series.all_day == new.all_day == original.all_day:
        start = at + (new_start - old_start)
        end = start + (series.end - series.start) + ((new_end - new_start) - (old_end - old_start))
    else:
        day = at.date() + (new_start.date() - old_start.date())
        start = datetime.combine(day, new_start.time())
        end = start + (new_end - new_start)
    return _Times(start, end, zone_name, new.all_day, old_start.date(), new_start.date())


def _moved_lines(series: _Series, times: _Times, first: date) -> list[str]:
    """The series' own repetition, following its new times. `first`: the day the series now starts."""
    lines = series.lines
    if times.start != series.start or times.moved_from != times.moved_to or series.all_day != times.all_day:
        repeat = series.repeat
        if repeat is not None:
            shifted = recurrence.moved(repeat, times.moved_from, times.moved_to)
            rule = recurrence.to_rule(shifted, first, None if times.all_day else ZoneInfo(times.zone))
            lines = recurrence.with_rule(lines, rule)
        elif times.moved_from != times.moved_to or series.all_day != times.all_day:
            raise ServiceError(
                "This event repeats in a way Windar cannot move to another day. "
                "Change this event only, or move the series in Google Calendar."
            )
    return lines


class GoogleApi:
    """The requests to Google Calendar, one method each."""

    keeps_deleted = True
    refuses_doubles = True
    default_alerts: tuple[int, ...] | None = None

    def __init__(self, token: Callable[[], str], http: httpx.Client | None = None) -> None:
        self._token = token
        self._http = http or httpx.Client(timeout=TIMEOUT)

    def close(self) -> None:
        self._http.close()

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._token()}"}

    def _pages(self, url: str, params: dict[str, Any]) -> Iterator[Raw]:
        page: str | None = None
        while True:
            query = {**params, **({"pageToken": page} if page else {})}
            body = json_body(send(self._http, "GET", url, params=query, headers=self._headers()))
            yield from cast("list[Raw]", body.get("items", []))
            page = body.get("nextPageToken")
            if not page:
                return

    @staticmethod
    def _event_url(calendar_id: str, google_id: str = "") -> str:
        base = f"{BASE_URL}/calendars/{quote(calendar_id, safe='')}/events"
        return f"{base}/{quote(google_id, safe='')}" if google_id else base

    def calendars(self) -> Iterator[Raw]:
        return self._pages(f"{BASE_URL}/users/me/calendarList", {"maxResults": 250})

    def events(self, calendar_id: str, since: datetime, until: datetime, query: str = "") -> Iterator[Raw]:
        params = {
            "timeMin": _rfc3339(since),
            "timeMax": _rfc3339(until),
            "singleEvents": "true",
            "orderBy": "startTime",
            "maxResults": PAGE_SIZE,
            **({"q": query} if query else {}),
        }
        return self._pages(self._event_url(calendar_id), params)

    def get(self, calendar_id: str, event_id: str) -> Raw:
        url = self._event_url(calendar_id, event_id)
        return json_body(send(self._http, "GET", url, headers=self._headers()))

    def insert(self, calendar_id: str, body: Raw, *, notify: bool) -> Raw:
        params = _write_params(body, guests=bool(body.get("attendees")), notify=notify)
        url = self._event_url(calendar_id)
        return json_body(send(self._http, "POST", url, params=params, json=body, headers=self._headers()))

    def patch(self, calendar_id: str, raw: Raw, body: Raw, *, notify: bool) -> Raw:
        guests = bool(raw.get("attendees") or body.get("attendees"))
        # If-Match: refused if it changes between the read and this write.
        match = {"If-Match": str(raw["etag"])} if raw.get("etag") else {}
        try:
            return json_body(
                send(
                    self._http,
                    "PATCH",
                    self._event_url(calendar_id, str(raw["id"])),
                    params=_write_params(body, guests=guests, notify=notify),
                    json=body,
                    headers={**self._headers(), **match},
                )
            )
        except Forbidden as exc:
            raise Forbidden(_NOT_YOURS) from exc

    def delete(self, calendar_id: str, event_id: str, *, notify: bool) -> None:
        params = {"sendUpdates": "all"} if notify else {}
        url = self._event_url(calendar_id, event_id)
        send(self._http, "DELETE", url, params=params, headers=self._headers())

    def move(self, calendar_id: str, event_id: str, destination: str) -> Raw:
        url = f"{self._event_url(calendar_id, event_id)}/move"
        params = {"destination": destination}
        return json_body(send(self._http, "POST", url, params=params, headers=self._headers()))

    def kept(self, calendar_id: str, event_id: str, *, notify: bool) -> Raw | None:
        raise NotImplementedError  # keeps_deleted

    def recreate(self, calendar_id: str, kept: Raw) -> Raw:
        raise NotImplementedError  # keeps_deleted

    def busy(self, emails: list[str], start: datetime, end: datetime) -> Busy:
        found: Busy = {}
        for first in range(0, len(emails), FREE_BUSY_MAX):
            some = emails[first : first + FREE_BUSY_MAX]
            asked = {"timeMin": _rfc3339(start), "timeMax": _rfc3339(end), "items": [{"id": e} for e in some]}
            try:
                body = json_body(
                    send(self._http, "POST", f"{BASE_URL}/freeBusy", json=asked, headers=self._headers())
                )
            except Forbidden as exc:
                raise Forbidden(NO_FREE_BUSY) from exc
            calendars = body.get("calendars")
            for email in some:
                raw = calendars.get(email) if isinstance(calendars, dict) else None
                known = isinstance(raw, dict) and not raw.get("errors")
                found[email] = (
                    [
                        (datetime.fromisoformat(b["start"]), datetime.fromisoformat(b["end"]))
                        for b in raw.get("busy", [])
                    ]
                    if known and isinstance(raw, dict)
                    else None
                )
        return found


class CalendarClient:
    """The calendars and events of one account, whatever its service."""

    def __init__(self, api: EventApi) -> None:
        self._api = api

    def close_connection(self) -> None:
        self._api.close()

    def search(self, query: str, calendar: Calendar, start: date, end: date, today: date) -> list[Event]:
        """Events in [start, end) with every word of `query` in their title, place, notes or guests:
        the closest to `today` in both directions."""

        def found(since: date, until: date, keep: deque[dict[str, Any]], pages: int) -> list[dict[str, Any]]:
            events = self._api.events(calendar.id, local_midnight(since), local_midnight(until), query)
            for n, item in enumerate(events):
                if (keep.maxlen is None and n >= SEARCH_LIMIT) or n >= pages * PAGE_SIZE:
                    break
                keep.append(item)
            return list(keep)

        raw: list[dict[str, Any]] = []
        if start < today:
            raw += found(start, min(end, today), deque(maxlen=SEARCH_LIMIT), _SEARCH_PAGES)
        if end > today:
            raw += found(max(start, today), end, deque(), 1)
        return parse_each(raw, lambda e: parse_event(e, calendar.id, calendar), "Google event")

    def calendar_list(self) -> list[tuple[Calendar, bool]]:
        """Every calendar in the user's list, with whether it is checked ('selected') in Google Calendar."""
        items = [c for c in self._api.calendars() if not c.get("deleted")]
        selected = {str(c.get("id")): bool(c.get("selected", False)) for c in items}
        calendars = parse_each(items, parse_calendar, "Google calendar")
        return [(c, selected.get(c.id, False)) for c in calendars]

    def calendars(self, only_ids: list[str] | None = None) -> list[Calendar]:
        """Calendars to show: the given ids, or those checked ('selected') in Google Calendar."""
        wanted = set(only_ids or [])
        return [c for c, selected in self.calendar_list() if (c.id in wanted if wanted else selected)]

    def events(
        self, calendar_id: str, start: date, end: date, calendar: Calendar | None = None
    ) -> list[Event]:
        """Events overlapping [start, end) local days, recurring events expanded."""
        found = self._api.events(calendar_id, local_midnight(start), local_midnight(end))
        return parse_each(found, lambda e: parse_event(e, calendar_id, calendar), "calendar event")

    def busy(self, emails: list[str], start: datetime, end: datetime) -> Busy:
        """When these people are busy. None: they do not share it with this account."""
        return self._api.busy(emails, start, end)

    def create(
        self,
        new: NewEvent,
        attachments: list[dict[str, Any]] | None = None,
        calendar: Calendar | None = None,
        event_id: str | None = None,
    ) -> Saved:
        """Insert an event. `attachments` are Drive files ({fileUrl, title, mimeType, fileId}).
        `event_id`: the id it must get, so that trying again after a lost answer makes no second one."""
        body = event_body(_aligned(new))
        body["id"] = event_id or new_event_id()
        if attachments:
            body["attachments"] = attachments
        raw = self._insert(new.calendar_id, body, notify=new.notify_guests)
        event = parse_event(raw, new.calendar_id, calendar)
        if event is None:
            raise Conflict("This event was deleted elsewhere.")
        return Saved(event, [Step("delete", str(raw["id"]), new.calendar_id, notify=new.notify_guests)])

    def _insert(self, calendar_id: str, body: Raw, *, notify: bool) -> Raw:
        return self._made(calendar_id, body, lambda b: self._api.insert(calendar_id, b, notify=notify))

    def _made(self, calendar_id: str, body: Raw, insert: Callable[[Raw], Raw]) -> Raw:
        """A new event, only once even if the answer to an earlier try was lost."""

        def settle(body: Raw) -> Raw:
            if not self._api.refuses_doubles:
                try:
                    return self._api.get(calendar_id, body["id"])
                except NotFound:
                    return insert(body)
            try:
                return insert(body)
            except AlreadyExists:
                return self._api.get(calendar_id, body["id"])

        return cast("Raw", journal.write(body, insert, settle))

    def _get(self, calendar_id: str, google_id: str) -> Raw:
        return cast("Raw", journal.read(lambda: self._api.get(calendar_id, google_id)))

    # ---- one write at a time ----------------------------------------------------------------------

    def _patch(
        self, calendar_id: str, raw: dict[str, Any], body: dict[str, Any], *, notify: bool
    ) -> tuple[dict[str, Any], Step]:
        """Change `raw` (the event as just read). Returns it as saved, and the step that sets it back."""
        google_id = str(raw["id"])
        guests = bool(raw.get("attendees") or body.get("attendees"))
        if body.get("reminders", {}).get("useDefault") and self._api.default_alerts is not None:
            alerts = [{"method": "popup", "minutes": m} for m in self._api.default_alerts]
            body = {**body, "reminders": {"useDefault": False, "overrides": alerts}}

        def patch(body: Raw, read: Raw = raw) -> Raw:
            return self._api.patch(calendar_id, read, body, notify=notify)

        def settle(body: dict[str, Any]) -> dict[str, Any]:
            try:
                now = self._api.get(calendar_id, google_id)
            except NotFound:
                raise Conflict("This event was deleted elsewhere.") from None
            if all(_same(key, body[key], _raw_value(now, key)) for key in body):
                return now
            if all(_same(key, _raw_value(raw, key), _raw_value(now, key)) for key in body):
                return patch(body, now)
            raise Conflict("This event changed elsewhere in the meantime.")

        saved = cast("dict[str, Any]", journal.write(body, patch, settle))
        before = {key: _raw_value(raw, key) for key in body}
        after = {key: _raw_value(saved, key) for key in body}
        undo = Step("patch", google_id, calendar_id, body=before, expect=after, notify=notify and guests)
        return saved, undo

    def _delete(self, calendar_id: str, google_id: str, *, notify: bool) -> Steps:
        """An event that is already gone counts as deleted."""
        kept: Raw | None = None
        if not self._api.keeps_deleted:
            try:
                kept = journal.read(lambda: self._api.kept(calendar_id, google_id, notify=notify))
            except NotFound:
                return []

        def delete(_plan: str) -> bool:
            try:
                self._api.delete(calendar_id, google_id, notify=notify)
            except NotFound:
                log.info("Event %s was already deleted", google_id)
                return False
            return True

        def settle(plan: str) -> bool:
            delete(plan)
            return True  # already gone: the earlier try did it

        deleted = journal.write(google_id, delete, settle)
        if not self._api.keeps_deleted:
            return [Step("recreate", google_id, calendar_id, body=kept)] if deleted and kept else []
        return [Step("restore", google_id, calendar_id, notify=notify)] if deleted else []

    def run(self, steps: Steps) -> Steps:
        """Take these steps. Returns the ones that take them back."""
        undo: Steps = []
        for step in steps:
            undo = [*self._run_one(step), *undo]
        return undo

    def _run_one(self, step: Step) -> Steps:
        if step.action == "delete":
            return self._delete(step.calendar_id, step.item_id, notify=step.notify)
        if step.action == "recreate":
            place = step.calendar_id
            made = self._made(place, step.body, lambda kept: self._api.recreate(place, kept))
            return [Step("delete", str(made["id"]), place, body={"was": step.item_id})]
        try:
            raw = self._get(step.calendar_id, step.item_id)
        except NotFound as exc:
            raise Conflict(_CHANGED_SINCE) from exc
        if step.action == "restore":
            self._patch(step.calendar_id, raw, {"status": "confirmed"}, notify=step.notify)
            return [Step("delete", step.item_id, step.calendar_id, notify=step.notify)]
        if step.action == "move":
            destination = str(step.body["calendar_id"])
            self._move(step.calendar_id, step.item_id, destination)
            return [Step("move", step.item_id, destination, body={"calendar_id": step.calendar_id})]
        for key, value in (step.expect or {}).items():
            if _comparable(value, key) != _comparable(_raw_value(raw, key), key):
                raise Conflict(_CHANGED_SINCE)
        _, undo = self._patch(step.calendar_id, raw, step.body, notify=step.notify)
        return [undo]

    def _move(self, calendar_id: str, google_id: str, destination: str) -> dict[str, Any]:
        def move(destination: str) -> Raw:
            return self._api.move(calendar_id, google_id, destination)

        def settle(destination: str) -> dict[str, Any]:
            try:
                there = self._api.get(destination, google_id)
            except NotFound:
                return move(destination)
            return move(destination) if there.get("status") == "cancelled" else there

        return cast("dict[str, Any]", journal.write(destination, move, settle))

    # ---- deleting ---------------------------------------------------------------------------------

    def delete(self, event_id: str, *, scope: Scope = "one", notify: bool = False) -> Steps:
        """Delete one event, or the series it belongs to: all of it, or from this occurrence on.
        Returns the steps that bring it back."""
        calendar_id, google_id = split_event_id(event_id)
        if scope == "one":
            return self._delete(calendar_id, google_id, notify=notify)
        raw = self._get(calendar_id, google_id)
        if not raw.get("recurringEventId"):
            return self._delete(calendar_id, google_id, notify=notify)
        series = _Series(self._get(calendar_id, str(raw["recurringEventId"])))
        split = _split_point(raw)
        if scope == "all" or _wall_clock(split, series.zone) <= series.start:
            return self._delete(calendar_id, series.id, notify=notify)
        lines = recurrence.with_rule(series.lines, _ended(series, split))
        _, undo = self._patch(calendar_id, series.raw, {"recurrence": lines}, notify=notify)
        return [undo]

    # ---- answering --------------------------------------------------------------------------------

    def respond(
        self, event_id: str, answer: Answer, *, scope: Scope = "one", calendar: Calendar | None = None
    ) -> Saved:
        """Answer an invitation, for this event or the whole series; its organizer is told."""
        calendar_id, google_id = split_event_id(event_id)
        raw = self._get(calendar_id, google_id)
        if scope != "one" and raw.get("recurringEventId"):
            raw = self._get(calendar_id, str(raw["recurringEventId"]))
        attendees = [dict(a) for a in raw.get("attendees") or []]
        me = next((a for a in attendees if a.get("self")), None)
        if me is None:
            raise ServiceError("You are not invited to this event.")
        me["responseStatus"] = answer
        saved, undo = self._patch(calendar_id, raw, {"attendees": attendees}, notify=True)
        event = parse_event(saved, calendar_id, calendar) if scope == "one" else None
        return Saved(event, [undo])

    # ---- changing ---------------------------------------------------------------------------------

    def series(self, event_id: str) -> SeriesInfo:
        """How the series of this event repeats."""
        calendar_id, google_id = split_event_id(event_id)
        raw = self._get(calendar_id, google_id)
        if raw.get("recurringEventId"):
            raw = self._get(calendar_id, str(raw["recurringEventId"]))
        if recurrence.rule_of(raw.get("recurrence") or []) is None:
            return SeriesInfo()
        repeat = _Series(raw).repeat
        return SeriesInfo(repeat=repeat, custom=repeat is None)

    def update(
        self,
        original: Event,
        new: NewEvent,
        calendar: Calendar | None = None,
        scope: Scope = "one",
        new_id: str | None = None,
    ) -> Saved:
        """Change what differs between `original` (the event as the user opened it) and `new`, moving it
        first when `new` names another calendar. The rest is not sent, so what the form does not show
        (further reminders, email ones) stays. Raises Conflict when a changed field also changed in
        Google Calendar meanwhile. `scope`: of a series, change this occurrence alone (its repetition
        stays), this one and those after it, or all of them. `new_id`: for the series that "this one and
        those after it" makes, so that trying again after a lost answer makes no second one."""
        calendar_id, google_id = split_event_id(original.id)
        try:
            raw = self._get(calendar_id, google_id)
        except NotFound as exc:
            raise Conflict("This event was deleted elsewhere, so it cannot be changed.") from exc
        current = parse_event(raw, calendar_id)
        if current is None:
            raise Conflict("This event was deleted or declined elsewhere, so it cannot be changed.")
        before = _event_fields(original)
        after = _new_fields(new, before)
        touched = {name for name in before if before[name] != after[name]}
        check_conflict("event", touched, before, _event_fields(current), after)

        if scope != "one" and raw.get("recurringEventId"):
            series = _Series(self._get(calendar_id, str(raw["recurringEventId"])))
            split = _split_point(raw)
            if scope == "following" and _wall_clock(split, series.zone) > series.start:
                return self._update_following(original, new, touched, series, split, new_id or new_event_id())
            return self._update_series(original, new, touched, series)

        full = event_body(new, patch=True)
        body = {key: full[key] for name in touched for key in _BODY_KEYS.get(name, ())}
        body |= _guests_and_meet(raw, new, touched)
        if "recurrence" in full and not raw.get("recurringEventId"):
            full = event_body(_aligned(new), patch=True)
            body["recurrence"] = full["recurrence"]
            body |= {"start": full["start"], "end": full["end"]}  # with the zone a series needs
        saved, undo = self._save(calendar_id, new, raw, body)
        repeats_now = "recurrence" in body
        return Saved(None if repeats_now else _parsed(saved, new.calendar_id, calendar), undo)

    def _save(
        self, calendar_id: str, new: NewEvent, raw: dict[str, Any], body: dict[str, Any]
    ) -> tuple[dict[str, Any], Steps]:
        """Move the event to the calendar `new` names, if another, then patch it."""
        undo: Steps = []
        google_id = str(raw["id"])
        if new.calendar_id != calendar_id:
            raw = self._move(calendar_id, google_id, new.calendar_id)
            undo = [Step("move", google_id, new.calendar_id, body={"calendar_id": calendar_id})]
        if body:
            raw, back = self._patch(new.calendar_id, raw, body, notify=new.notify_guests)
            undo = [back, *undo]
        return raw, undo

    def _series_body(
        self, original: Event, new: NewEvent, touched: set[str], series: _Series, at: datetime
    ) -> tuple[dict[str, Any], list[str]]:
        """What changes in a series whose occurrence `at` is to become like `new`: the fields to patch,
        and its recurrence lines (empty: it no longer repeats)."""
        full = event_body(new.model_copy(update={"recurrence": None}), patch=True)
        body = {
            key: full[key] for name in touched - {"time"} for key in _BODY_KEYS.get(name, ()) if key in full
        }
        body |= _guests_and_meet(series.raw, new, touched)
        lines, repeat = series.lines, series.repeat if series.lines else None
        times = _Times(
            at, at + (series.end - series.start), series.zone_name, series.all_day, at.date(), at.date()
        )
        moving = "time" in touched
        if moving:
            times = _series_times(series, at, original, new)
            days = times.moved_to - times.moved_from
            clock = times.start - at - days
            first = recurrence.after_move(repeat, at.date(), times.moved_from, times.moved_to)
            if first:  # only one of its weekdays moves: the others stay where they are
                times = _starting(times, first)
            lines = _moved_lines(series, times, times.start.date())
            only = recurrence.weekday(times.moved_from) if first else None
            lines = [x if x.startswith("RRULE:") else recurrence.shifted(x, clock, days, only) for x in lines]
            if repeat:
                repeat = recurrence.moved(repeat, times.moved_from, times.moved_to)
        changed = "recurrence" in new.model_fields_set and new.recurrence != series.repeat
        if changed:
            repeat = new.recurrence
        if repeat and (moving or changed):  # a series must start on one of its own days
            day = recurrence.first_day(repeat, times.start.date())
            moving = moving or day != at.date()
            times = _starting(times, day)
        if moving:
            for key, value in (("start", times.start), ("end", times.end)):
                body[key] = _raw_when(value, times.zone, all_day=times.all_day, patch=True)
        if changed:
            zone = None if times.all_day else ZoneInfo(times.zone)
            lines = [recurrence.to_rule(repeat, times.start.date(), zone)] if repeat else []
        return body, lines

    def _update_series(self, original: Event, new: NewEvent, touched: set[str], series: _Series) -> Saved:
        calendar_id, _ = split_event_id(original.id)
        body, lines = self._series_body(original, new, touched, series, series.start)
        if lines != series.lines:
            body["recurrence"] = lines
        _, undo = self._save(calendar_id, new, series.raw, body)
        return Saved(None, undo)

    def _update_following(  # noqa: PLR0917
        self,
        original: Event,
        new: NewEvent,
        touched: set[str],
        series: _Series,
        split: date | datetime,
        new_id: str,
    ) -> Saved:
        """End the series before `split` and start a new one there with the changes: how Google Calendar
        itself does it. The new one is made first, so a failure in between loses nothing."""
        calendar_id, _ = split_event_id(original.id)
        at = _wall_clock(split, series.zone)
        change, lines = self._series_body(original, new, touched, series, at)
        rule = recurrence.rule_of(lines)
        if rule and "COUNT=" in rule and "COUNT=" in series.rule and new.recurrence in (None, series.repeat):
            total = int(rule.split("COUNT=")[1].split(";")[0])
            left = total - recurrence.count_before(series.rule, series.start, at)
            lines = recurrence.with_rule(lines, recurrence.with_count(rule, max(left, 1)))
        body = {key: series.raw[key] for key in _COPIED if key in series.raw}
        length = series.end - series.start
        body["start"] = _raw_when(at, series.zone_name, all_day=series.all_day, patch=False)
        body["end"] = _raw_when(at + length, series.zone_name, all_day=series.all_day, patch=False)
        body |= change
        for key in ("start", "end"):
            body[key] = {name: value for name, value in body[key].items() if value is not None}
        body = {key: value for key, value in body.items() if value is not None}
        body["id"] = new_id
        if lines:
            body["recurrence"] = lines
        made = self._insert(new.calendar_id, body, notify=new.notify_guests)
        ended = recurrence.with_rule(series.lines, _ended(series, split))
        try:
            _, back = self._patch(calendar_id, series.raw, {"recurrence": ended}, notify=new.notify_guests)
        except ServiceUnavailable:
            raise  # it may have got through: trying again goes on from here
        except ServiceError:
            self._delete(new.calendar_id, str(made["id"]), notify=new.notify_guests)
            raise
        delete = Step("delete", str(made["id"]), new.calendar_id, notify=new.notify_guests)
        return Saved(None, [back, delete])


class GoogleCalendarClient(CalendarClient):
    def __init__(self, token: Callable[[], str], http: httpx.Client | None = None) -> None:
        super().__init__(GoogleApi(token, http))


def new_event_id() -> str:
    """Google takes ids of the digits and the letters a to v: a hex UUID fits."""
    return uuid.uuid4().hex


def _parsed(raw: dict[str, Any], calendar_id: str, calendar: Calendar | None) -> Event:
    event = parse_event(raw, calendar_id, calendar)
    if event is None:
        raise ValueError("Google returned a cancelled event")
    return event


def _split_point(instance: dict[str, Any]) -> date | datetime:
    """When this occurrence was due by the series' rule, even if it was moved since."""
    when = _when(instance.get("originalStartTime") or instance["start"])
    return when.astimezone(UTC) if isinstance(when, datetime) else when


def _ended(series: _Series, split: date | datetime) -> str:
    """The rule of the series, made to stop before the occurrence due at `split`."""
    return recurrence.ended_before(series.rule, _wall_clock(split, series.zone).date(), series.rule_zone)


def _starting(times: _Times, day: date) -> _Times:
    """The same time of day and length, on another day."""
    start = datetime.combine(day, times.start.time())
    return replace(times, start=start, end=start + (times.end - times.start))


def _guests_and_meet(raw: dict[str, Any], new: NewEvent, touched: set[str]) -> dict[str, Any]:
    body: dict[str, Any] = {}
    if "guests" in touched:
        body["attendees"] = _attendees_body(raw, {g.lower() for g in new.guests or []})
    if "video call" in touched:
        body["conferenceData"] = _new_meet() if new.meet else None
    return body


def _write_params(body: dict[str, Any], *, guests: bool, notify: bool) -> dict[str, str]:
    """What the API needs to be told about a write: these fields are ignored otherwise."""
    params: dict[str, str] = {}
    if body.get("attachments"):
        params["supportsAttachments"] = "true"
    if "conferenceData" in body:
        params["conferenceDataVersion"] = "1"
    if guests:
        params["sendUpdates"] = "all" if notify else "none"
    return params
