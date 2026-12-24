"""iCloud calendars, over CalDAV: every event is a small .ics file on Apple's server.

The user signs in with their Apple ID and an app-specific password, made on Apple's site for Windar alone.
Events are translated to and from Google's format (see event_api.py)."""

import copy
import logging
import re
import threading
from collections.abc import Iterable, Iterator
from datetime import UTC, date, datetime, timedelta
from typing import Any, cast
from urllib.parse import quote, unquote, urljoin, urlsplit
from xml.etree import ElementTree
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx
import icalendar
import recurring_ical_events
from dateutil.rrule import rrulestr
from icalendar.parser import Contentline

from .errors import AlreadyExists, AuthRequired, Conflict, NotFound, ServiceError
from .event_api import NO_ATTACHMENTS, NO_FREE_BUSY_HERE, NO_MOVE, Busy, Raw
from .http import TIMEOUT, send
from .secrets import SecretStore

log = logging.getLogger(__name__)

START = "https://caldav.icloud.com/"
DAV, CAL, APPLE = "{DAV:}", "{urn:ietf:params:xml:ns:caldav}", "{http://apple.com/ns/ical/}"
_KEY = re.compile(r"[0-9a-f]{32}")
_PARTSTAT = {
    "ACCEPTED": "accepted",
    "TENTATIVE": "tentative",
    "DECLINED": "declined",
}
_ANSWERS = {answer: stat for stat, answer in _PARTSTAT.items()} | {"needsAction": "NEEDS-ACTION"}
ALWAYS_EMAILS = "iCloud always tells the guests about a change. Save it again and choose to tell them."
NO_GUESTS = "Windar cannot change the guests of an iCloud event. Do it on iCloud.com."


class ICloudAuth:
    def __init__(self, apple_id: str, secrets: SecretStore, key: str) -> None:
        self.apple_id = apple_id
        self._secrets = secrets
        self._key = key

    def is_authorized(self) -> bool:
        return self._secrets.get(self._key) is not None

    def invalidate(self) -> None:
        """A password does not expire by itself: there is nothing to renew."""

    def sign_in(self, password: str) -> None:
        self._secrets.set(self._key, password)

    def sign_out(self) -> None:
        self._secrets.delete(self._key)

    def basic(self) -> httpx.BasicAuth:
        password = self._secrets.get(self._key)
        if password is None:
            raise AuthRequired("iCloud is not connected")
        return httpx.BasicAuth(self.apple_id, password)


def _checked(url: str) -> str:
    """The password goes to Apple only."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if parts.scheme != "https" or not host.endswith(".icloud.com") or parts.username:
        raise ServiceError("iCloud answered with an unexpected address")
    return url


# ---- the files -------------------------------------------------------------------------------------


def _zone_name(value: datetime) -> str:
    key = getattr(value.tzinfo, "key", None)
    try:
        return ZoneInfo(key).key if key else "UTC"
    except (ZoneInfoNotFoundError, ValueError):
        return "UTC"


def _from_when(value: date | datetime) -> Raw:
    if not isinstance(value, datetime):
        return {"date": value.isoformat()}
    if value.tzinfo is None:  # floating: the same clock time everywhere
        value = value.astimezone(UTC)
    zone = _zone_name(value)
    return {"dateTime": value.astimezone(ZoneInfo(zone)).isoformat(), "timeZone": zone}


def _to_when(value: Raw) -> date | datetime:
    if value.get("date"):
        return date.fromisoformat(value["date"])
    moment = datetime.fromisoformat(value["dateTime"])
    zone = ZoneInfo(value.get("timeZone") or "UTC")
    return moment.replace(tzinfo=zone) if moment.tzinfo is None else moment.astimezone(zone)


def _stamp(value: date | datetime) -> str:
    """Names one occurrence in its event id."""
    if isinstance(value, datetime):
        return value.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
    return value.strftime("%Y%m%d")


def _all(item: Any, name: str) -> list[Any]:  # noqa: ANN401 (icalendar components are untyped)
    value = item.get(name)
    return [] if value is None else value if isinstance(value, list) else [value]


def _span(item: Any) -> tuple[date | datetime, date | datetime]:  # noqa: ANN401
    start = item["DTSTART"].dt
    if "DTEND" in item:
        return start, item["DTEND"].dt
    if "DURATION" in item:
        return start, start + item["DURATION"].dt
    return start, start if isinstance(start, datetime) else start + timedelta(days=1)


def _address(value: object) -> str:
    return str(value).strip().lower().removeprefix("mailto:")


def _people(item: Any, mine: set[str]) -> list[Raw]:  # noqa: ANN401
    chief = _address(item.get("ORGANIZER", ""))
    return [
        {
            "email": _address(a),
            "displayName": str(a.params.get("CN", "")) or _address(a),
            "responseStatus": _PARTSTAT.get(str(a.params.get("PARTSTAT", "")).upper(), "needsAction"),
            **({"self": True} if _address(a) in mine else {}),
            **({"organizer": True} if _address(a) == chief else {}),
        }
        for a in _all(item, "ATTENDEE")
    ]


def _is_alert(part: Any) -> bool:  # noqa: ANN401
    return part.name == "VALARM" and str(part.get("ACTION", "")).upper() in ("DISPLAY", "AUDIO")


def _alerts(item: Any) -> list[Raw]:  # noqa: ANN401
    """The alerts at some time before the start; others (on a fixed date, after the start) are left alone."""
    found = []
    for part in item.subcomponents:
        trigger = part.get("TRIGGER") if _is_alert(part) else None
        before = getattr(trigger, "dt", None)
        if isinstance(before, timedelta) and before <= timedelta(0):
            found.append(int(-before.total_seconds()) // 60)
    return [{"method": "popup", "minutes": minutes} for minutes in sorted(set(found))]


def _lines(item: Any) -> list[str]:  # noqa: ANN401
    return [
        str(Contentline.from_parts(name, value.params, value))
        for name in ("RRULE", "EXDATE", "RDATE")
        for value in _all(item, name)
    ]


def _raw(item: Any, event_id: str, etag: str | None, mine: set[str]) -> Raw:  # noqa: ANN401
    start, end = _span(item)
    chief = _address(item.get("ORGANIZER", ""))
    raw: Raw = {
        "id": event_id,
        "etag": etag,
        "status": "cancelled" if str(item.get("STATUS", "")).upper() == "CANCELLED" else "confirmed",
        "summary": str(item.get("SUMMARY", "")),
        "location": str(item.get("LOCATION", "")),
        "description": str(item.get("DESCRIPTION", "")),
        "start": _from_when(start),
        "end": _from_when(end),
        "reminders": {"useDefault": False, "overrides": _alerts(item)},
        "organizer": {"self": not chief or chief in mine},
        "attendees": _people(item, mine),
    }
    lines = _lines(item)
    return {**raw, "recurrence": lines} if lines else raw


def _parse(text: str) -> Any:  # noqa: ANN401
    try:
        return icalendar.Calendar.from_ical(text)
    except ValueError as exc:
        raise ServiceError("iCloud gave an event that cannot be read") from exc


def _master(calendar: Any) -> Any:  # noqa: ANN401
    found = next((e for e in calendar.walk("VEVENT") if "RECURRENCE-ID" not in e), None)
    if found is None:
        raise NotFound("This file holds no event")
    return found


def _changed_occurrence(calendar: Any, stamp: str) -> Any:  # noqa: ANN401
    events = calendar.walk("VEVENT")
    return next((e for e in events if "RECURRENCE-ID" in e and _stamp(e["RECURRENCE-ID"].dt) == stamp), None)


def _occurrence(calendar: Any, stamp: str) -> Any:  # noqa: ANN401
    """One occurrence of the series as it is now: a changed one, or worked out from the rule."""
    changed = _changed_occurrence(calendar, stamp)
    if changed is not None:
        return changed
    day = datetime.strptime(stamp[:8], "%Y%m%d").replace(tzinfo=UTC)
    around = recurring_ical_events.of(calendar).between(day - timedelta(days=2), day + timedelta(days=3))
    found = next((e for e in around if "RECURRENCE-ID" in e and _stamp(e["RECURRENCE-ID"].dt) == stamp), None)
    if found is None:
        raise NotFound("This occurrence no longer exists")
    return found


def _put(item: Any, name: str, value: object) -> None:  # noqa: ANN401
    item.pop(name, None)
    if value not in (None, ""):
        item.add(name, value)


def _apply(item: Any, body: Raw) -> None:  # noqa: ANN401
    """Write what a body in Google's format says into the event."""
    for key, name in (("summary", "SUMMARY"), ("location", "LOCATION"), ("description", "DESCRIPTION")):
        if key in body:
            _put(item, name, body[key])
    if "start" in body:
        item.pop("DURATION", None)
        _put(item, "DTSTART", _to_when(body["start"]))
        _put(item, "DTEND", _to_when(body["end"]))
    if "reminders" in body:
        item.subcomponents = [part for part in item.subcomponents if not _is_alert(part)]
        for reminder in body["reminders"].get("overrides") or []:
            alarm = icalendar.Alarm()
            alarm.add("ACTION", "DISPLAY")
            alarm.add("DESCRIPTION", str(item.get("SUMMARY", "")) or "Reminder")
            alarm.add("TRIGGER", timedelta(minutes=-int(reminder["minutes"])))
            item.add_component(alarm)
    if "recurrence" in body:
        for name in ("RRULE", "EXDATE", "RDATE"):
            item.pop(name, None)
        text = "\r\n".join(["BEGIN:VEVENT", *(body["recurrence"] or []), "END:VEVENT", ""])
        given = cast("Any", icalendar.Event.from_ical(text))
        for name in ("RRULE", "EXDATE", "RDATE"):
            if name in given:
                item[name] = given[name]
    now = datetime.now(UTC)
    _put(item, "DTSTAMP", now)
    _put(item, "LAST-MODIFIED", now)
    _put(item, "SEQUENCE", int(item.get("SEQUENCE", 0)) + 1)


def _clock(value: date | datetime, like: date | datetime) -> datetime:
    """Wall-clock time in the zone of `like`; midnight for a day."""
    if isinstance(value, datetime):
        zone = like.tzinfo if isinstance(like, datetime) else None
        return value.astimezone(zone).replace(tzinfo=None) if zone else value.replace(tzinfo=None)
    return datetime(value.year, value.month, value.day)  # noqa: DTZ001 (wall-clock time)


def _follow(calendar: Any, before: date | datetime) -> None:  # noqa: ANN401
    """The series moved or ends elsewhere: its changed occurrences go along, and those it no longer has
    are dropped. `before`: when it used to start."""
    master = _master(calendar)
    start = master["DTSTART"].dt
    by = _clock(start, start) - _clock(before, before)
    rule = _all(master, "RRULE")
    ends = rule[0].get("UNTIL", [None])[0] if rule else None
    series = (
        rrulestr(re.sub(r";?UNTIL=[^;]*", "", rule[0].to_ical().decode()), dtstart=_clock(start, start))
        if rule
        else None
    )
    kept = []
    for part in calendar.subcomponents:
        if part.name == "VEVENT" and "RECURRENCE-ID" in part:
            at = _clock(part["RECURRENCE-ID"].dt, before) + by
            late = ends is not None and at > _clock(ends, start)
            if series is None or late or series.before(at, inc=True) != at:
                continue
            if by:
                zone = start.tzinfo if isinstance(start, datetime) else None
                _put(part, "RECURRENCE-ID", at.replace(tzinfo=zone) if zone else at.date())
        kept.append(part)
    calendar.subcomponents = kept


# ---- requests --------------------------------------------------------------------------------------


class ICloudApi:
    keeps_deleted = False
    refuses_doubles = True
    default_alerts: tuple[int, ...] | None = ()

    def __init__(self, auth: ICloudAuth, http: httpx.Client | None = None) -> None:
        self._auth = auth
        self._http = http or httpx.Client(timeout=TIMEOUT)  # does not follow redirects
        self._home: tuple[str, set[str]] | None = None
        self._lock = threading.Lock()

    def close(self) -> None:
        self._http.close()

    def _send(self, method: str, url: str, **kwargs: Any) -> httpx.Response:  # noqa: ANN401
        return send(self._http, method, _checked(url), auth=self._auth.basic(), **kwargs)

    def _ask(self, method: str, url: str, xml: str, depth: int) -> list[tuple[str, dict[str, Any]]]:
        """A WebDAV question. Returns the address and the found properties of each answer."""
        headers = {"Depth": str(depth), "Content-Type": "application/xml; charset=utf-8"}
        text = self._send(method, url, content=xml.encode(), headers=headers).text
        if "<!DOCTYPE" in text or "<!ENTITY" in text:
            raise ServiceError("iCloud answered with something unexpected")
        try:
            tree = ElementTree.fromstring(text)  # noqa: S314 (no DOCTYPE, so no entities)
        except ElementTree.ParseError as exc:
            raise ServiceError("iCloud answered with something unexpected") from exc
        found = []
        for answer in tree.iter(f"{DAV}response"):
            properties: dict[str, Any] = {}
            for group in answer.iter(f"{DAV}propstat"):
                if " 200" in group.findtext(f"{DAV}status", ""):
                    properties |= {p.tag: p for p in group.findall(f"{DAV}prop/*")}
            found.append((urljoin(url, answer.findtext(f"{DAV}href", "").strip()), properties))
        return found

    def _property(self, url: str, names: str, tag: str) -> Any:  # noqa: ANN401
        xml = (
            f'<propfind xmlns="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav"><prop>{names}</prop></propfind>'
        )
        for _, properties in self._ask("PROPFIND", url, xml, 0):
            if tag in properties:
                return properties[tag]
        raise ServiceError("iCloud did not say where the calendars are")

    def _account(self) -> tuple[str, set[str]]:
        """Where the calendars are, and the user's addresses."""
        with self._lock:
            if self._home is None:
                user = self._property(START, "<current-user-principal/>", f"{DAV}current-user-principal")
                principal = urljoin(START, user.findtext(f"{DAV}href", "").strip())
                names = "<c:calendar-home-set/><c:calendar-user-address-set/>"
                home = self._property(principal, names, f"{CAL}calendar-home-set")
                places = self._property(principal, names, f"{CAL}calendar-user-address-set")
                mine = {_address(h.text) for h in places.iter(f"{DAV}href") if "@" in (h.text or "")}
                url = urljoin(principal, home.findtext(f"{DAV}href", "").strip())
                self._home = (_checked(url), mine | {self._auth.apple_id.lower()})
            return self._home

    def calendars(self) -> Iterator[Raw]:
        xml = (
            '<propfind xmlns="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav" '
            'xmlns:a="http://apple.com/ns/ical/"><prop><displayname/><resourcetype/>'
            "<current-user-privilege-set/><c:supported-calendar-component-set/><a:calendar-color/>"
            "</prop></propfind>"
        )
        for url, found in self._ask("PROPFIND", self._account()[0], xml, 1):
            kind = found.get(f"{DAV}resourcetype")
            if kind is None or kind.find(f"{CAL}calendar") is None:
                continue
            holds = found.get(f"{CAL}supported-calendar-component-set")
            if holds is not None and "VEVENT" not in {c.get("name") for c in holds}:
                continue  # reminders
            rights = found.get(f"{DAV}current-user-privilege-set")
            allowed = {p.tag for p in rights.iter()} if rights is not None else {f"{DAV}write"}
            color = str(getattr(found.get(f"{APPLE}calendar-color"), "text", "") or "").strip()[:7]
            yield {
                "id": url,
                "summary": getattr(found.get(f"{DAV}displayname"), "text", None) or "iCloud",
                "backgroundColor": color if re.fullmatch(r"#[0-9a-fA-F]{6}", color) else "#30a5ff",
                "accessRole": (
                    "writer"
                    if allowed & {f"{DAV}{right}" for right in ("write", "write-content", "all")}
                    else "reader"
                ),
                "selected": True,
            }

    def events(self, calendar_id: str, since: datetime, until: datetime, query: str = "") -> Iterable[Raw]:
        start, end = (moment.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ") for moment in (since, until))
        xml = (
            '<c:calendar-query xmlns="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav"><prop><getetag/>'
            '<c:calendar-data/></prop><c:filter><c:comp-filter name="VCALENDAR"><c:comp-filter name="VEVENT">'
            f'<c:time-range start="{start}" end="{end}"/></c:comp-filter></c:comp-filter></c:filter>'
            "</c:calendar-query>"
        )
        mine = self._account()[1]
        words = query.casefold().split()
        found: list[Raw] = []
        for url, properties in self._ask("REPORT", calendar_id, xml, 1):
            data = properties.get(f"{CAL}calendar-data")
            if data is None or not data.text:
                continue
            etag = getattr(properties.get(f"{DAV}getetag"), "text", None)
            try:
                every = list(self._listed(_parse(data.text), _name(url), etag, mine, since, until))
            except (ServiceError, KeyError, TypeError, ValueError, AttributeError):
                log.warning("Skipping an iCloud event that could not be read", exc_info=True)
                continue
            found += [event for event in every if _has(event, words)]
        return sorted(found, key=lambda event: _order(event["start"]))

    @staticmethod
    def _listed(  # noqa: PLR0917
        calendar: Any,  # noqa: ANN401
        name: str,
        etag: str | None,
        mine: set[str],
        since: datetime,
        until: datetime,
    ) -> Iterator[Raw]:
        events = calendar.walk("VEVENT")
        series = any("RRULE" in e or "RDATE" in e or "RECURRENCE-ID" in e for e in events)
        for item in recurring_ical_events.of(calendar).between(since, until):
            yield _one_of(item, name, etag, mine) if series else _raw(item, name, etag, mine)

    def _file(self, calendar_id: str, name: str) -> str:
        return urljoin(calendar_id if calendar_id.endswith("/") else f"{calendar_id}/", name)

    def _read(self, calendar_id: str, name: str) -> tuple[Any, str | None]:
        response = self._send("GET", self._file(calendar_id, name))
        return _parse(response.text), response.headers.get("ETag")

    def _write(self, calendar_id: str, name: str, calendar: Any, condition: dict[str, str]) -> None:  # noqa: ANN401
        calendar.add_missing_timezones()
        headers = {"Content-Type": "text/calendar; charset=utf-8", **condition}
        self._send("PUT", self._file(calendar_id, name), content=calendar.to_ical(), headers=headers)

    def _create(self, calendar_id: str, name: str, calendar: Any) -> None:  # noqa: ANN401
        try:
            self._write(calendar_id, name, calendar, {"If-None-Match": "*"})
        except Conflict as exc:
            raise AlreadyExists("This event is already there") from exc

    def get(self, calendar_id: str, event_id: str) -> Raw:
        name, _, stamp = event_id.partition("!")
        if _KEY.fullmatch(name):
            name += ".ics"
        calendar, etag = self._read(calendar_id, name)
        mine = self._account()[1]
        if stamp:
            return _one_of(_occurrence(calendar, stamp), name, etag, mine)
        return _raw(_master(calendar), name, etag, mine)

    def insert(self, calendar_id: str, body: Raw, *, notify: bool) -> Raw:
        if any(not a.get("self") for a in body.get("attendees") or []):
            raise ServiceError(NO_GUESTS)
        if body.get("attachments"):
            raise ServiceError(NO_ATTACHMENTS)
        calendar = icalendar.Calendar()
        calendar.add("PRODID", "-//Windar//Windar//EN")
        calendar.add("VERSION", "2.0")
        event = icalendar.Event()
        event.add("UID", f"{body['id']}@windar")
        _apply(event, body)
        calendar.add_component(event)
        self._create(calendar_id, f"{body['id']}.ics", calendar)
        return self.get(calendar_id, body["id"])

    def patch(self, calendar_id: str, raw: Raw, body: Raw, *, notify: bool) -> Raw:
        name, _, stamp = str(raw["id"]).partition("!")
        mine = self._account()[1]
        answer = _answered(raw, body)
        others = any(not a.get("self") for a in raw.get("attendees") or [])
        if others and not notify and not answer and body.keys() - {"reminders"}:
            raise ServiceError(ALWAYS_EMAILS)
        calendar, etag = self._read(calendar_id, name)
        if raw.get("etag") and etag != raw["etag"]:
            raise Conflict("This item changed elsewhere in the meantime. Close this form and open it again.")
        item = _master(calendar) if not stamp else _occurrence(calendar, stamp)
        if stamp and _changed_occurrence(calendar, stamp) is None:
            item = copy.deepcopy(item)  # from now on this occurrence has its own entry in the file
            for line in ("RRULE", "EXDATE", "RDATE"):
                item.pop(line, None)
            calendar.add_component(item)
        before = item["DTSTART"].dt
        _apply(item, body)
        if answer:
            for guest in _all(item, "ATTENDEE"):
                if _address(guest) in mine:
                    guest.params["PARTSTAT"] = _ANSWERS[answer]
        if not stamp and ("start" in body or "recurrence" in body):
            _follow(calendar, before)
        self._write(calendar_id, name, calendar, {"If-Match": etag} if etag else {})
        return self.get(calendar_id, raw["id"])

    def delete(self, calendar_id: str, event_id: str, *, notify: bool) -> None:
        name, _, stamp = event_id.partition("!")
        if not stamp:
            self._send("DELETE", self._file(calendar_id, name))
            return
        calendar, etag = self._read(calendar_id, name)
        item = _occurrence(calendar, stamp)
        changed = _changed_occurrence(calendar, stamp)
        calendar.subcomponents = [part for part in calendar.subcomponents if part is not changed]
        master = _master(calendar)
        master.add("EXDATE", item["RECURRENCE-ID"].dt)
        _apply(master, {})
        self._write(calendar_id, name, calendar, {"If-Match": etag} if etag else {})

    def move(self, calendar_id: str, event_id: str, destination: str) -> Raw:
        raise ServiceError(NO_MOVE)

    def kept(self, calendar_id: str, event_id: str, *, notify: bool) -> Raw | None:
        """The file as it was. An event with guests does not come back: they would be invited anew."""
        raw = self.get(calendar_id, event_id)
        if raw["attendees"]:
            if raw["organizer"]["self"] and not notify:
                raise ServiceError(ALWAYS_EMAILS)
            return None
        calendar, _ = self._read(calendar_id, event_id.partition("!")[0])
        return {"id": event_id, "text": calendar.to_ical().decode()}

    def recreate(self, calendar_id: str, kept: Raw) -> Raw:
        name, _, stamp = str(kept["id"]).partition("!")
        old = _parse(kept["text"])
        if not stamp:
            self._create(calendar_id, name, old)
            return self.get(calendar_id, name)
        # One occurrence: the rest of the series may have changed since, so only this day comes back.
        calendar, etag = self._read(calendar_id, name)
        master = _master(calendar)
        left_out = [day.dt for group in _all(master, "EXDATE") for day in group.dts]
        master.pop("EXDATE", None)
        for day in left_out:
            if _stamp(day) != stamp:
                master.add("EXDATE", day)
        changed = _changed_occurrence(old, stamp)
        if changed is not None and _changed_occurrence(calendar, stamp) is None:
            calendar.add_component(changed)
        _apply(master, {})
        self._write(calendar_id, name, calendar, {"If-Match": etag} if etag else {})
        return self.get(calendar_id, kept["id"])

    def busy(self, emails: list[str], start: datetime, end: datetime) -> Busy:
        raise ServiceError(NO_FREE_BUSY_HERE)


def _name(url: str) -> str:
    """The last part of a file's address, safe in an event id."""
    return quote(unquote(urlsplit(url).path.rstrip("/").rpartition("/")[2]), safe="")


def _one_of(item: Any, name: str, etag: str | None, mine: set[str]) -> Raw:  # noqa: ANN401
    """An occurrence of a series."""
    due = item["RECURRENCE-ID"].dt
    raw = _raw(item, f"{name}!{_stamp(due)}", etag, mine)
    raw.pop("recurrence", None)
    return {**raw, "recurringEventId": name, "originalStartTime": _from_when(due)}


def _has(event: Raw, words: list[str]) -> bool:
    people = " ".join(f"{a['email']} {a['displayName']}" for a in event["attendees"])
    text = " ".join([event["summary"], event["location"], event["description"], people]).casefold()
    return all(word in text for word in words)


def _order(when: Raw) -> datetime:
    value = _to_when(when)
    if isinstance(value, datetime):
        return value
    return datetime(value.year, value.month, value.day).astimezone()


def _answered(raw: Raw, body: Raw) -> str | None:
    """The user's new answer. Any other change of the guests is refused."""
    if "attendees" not in body:
        return None

    def split(guests: list[Raw]) -> tuple[str | None, set[str]]:
        mine = next((a.get("responseStatus") for a in guests if a.get("self")), None)
        return mine, {a["email"].lower() for a in guests}

    (was, before), (now, after) = split(raw.get("attendees") or []), split(body["attendees"])
    if before != after:
        raise ServiceError(NO_GUESTS)
    return now if now != was else None
