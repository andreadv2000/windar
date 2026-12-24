"""Outlook and Microsoft 365 calendars, through Microsoft Graph.

The user signs in through an app registration of their own (free, no secret): OAuth with PKCE and an answer
to a local address. Events are translated to and from Google's format (see event_api.py)."""

import base64
import hashlib
import logging
import re
import secrets as random
import threading
import time
import webbrowser
from collections.abc import Callable, Iterable, Iterator
from datetime import UTC, date, datetime, timedelta
from functools import cache
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any, cast
from urllib.parse import parse_qs, quote, urlencode, urlsplit
from zoneinfo import ZoneInfo, available_timezones

import httpx
from icalendar.timezone.windows_to_olson import WINDOWS_TO_OLSON

from . import recurrence
from .errors import AuthRequired, Forbidden, NotFound, NotSent, ServiceError
from .event_api import NO_ATTACHMENTS, NO_FREE_BUSY_HERE, NO_MOVE, Busy, Raw
from .http import TIMEOUT, json_body, send
from .secrets import SecretStore

log = logging.getLogger(__name__)

AUTHORITY = "https://login.microsoftonline.com/common/oauth2/v2.0"
GRAPH = "https://graph.microsoft.com/v1.0"
SCOPES = "offline_access User.Read Calendars.ReadWrite"
SIGN_IN_TIMEOUT_S = 300
EARLY = 120
"""Seconds before its end at which an access token is replaced."""
_CLIENT_ID = re.compile(r"[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}")
_KEY = re.compile(r"[0-9a-f]{32}")
_KEY_PROPERTY = "String {6c1b2a0e-6f0a-4f0e-9d8b-0b7a5d3c1e42} Name WindarKey"
"""Where an event keeps the key it was made with, to find it again after a lost answer."""
SEARCH_SPAN = timedelta(days=365)
_FIELDS = (
    "id,subject,body,start,end,isAllDay,location,attendees,organizer,isOrganizer,responseStatus,isCancelled,"
    "isReminderOn,reminderMinutesBeforeStart,recurrence,seriesMasterId,type,originalStart,"
    "originalStartTimeZone,onlineMeeting,isOnlineMeeting"
)
_COLORS = {
    "lightBlue": "#5ea9ea",
    "lightGreen": "#5fbe7d",
    "lightOrange": "#f0903b",
    "lightGray": "#9a9a9a",
    "lightYellow": "#e8c62b",
    "lightTeal": "#33bab1",
    "lightPink": "#e67c9b",
    "lightBrown": "#b08a6a",
    "lightRed": "#e7686a",
}
_ANSWERS = {
    "accepted": "accepted",
    "organizer": "accepted",
    "tentativelyAccepted": "tentative",
    "declined": "declined",
}
_ACTIONS = {"accepted": "accept", "tentative": "tentativelyAccept", "declined": "decline"}
_DAYS = {
    "MO": "monday",
    "TU": "tuesday",
    "WE": "wednesday",
    "TH": "thursday",
    "FR": "friday",
    "SA": "saturday",
    "SU": "sunday",
}
_CODES = {name: code for code, name in _DAYS.items()}
_INDEXES = {1: "first", 2: "second", 3: "third", 4: "fourth", -1: "last"}
_POSITIONS = {name: n for n, name in _INDEXES.items()}
ALWAYS_EMAILS = "Outlook always emails the guests about a change. Save it again and choose to tell them."
_NO_RULE = "Outlook cannot repeat an event this way."


# ---- signing in ------------------------------------------------------------------------------------


class MicrosoftAuth:
    def __init__(
        self, client_id: str, secrets: SecretStore, key: str, http: httpx.Client | None = None
    ) -> None:
        self._client_id = client_id
        self._secrets = secrets
        self._key = key
        self._http = http or httpx.Client(timeout=TIMEOUT)
        self._token: tuple[str, float] | None = None
        self._lock = threading.Lock()

    def is_authorized(self) -> bool:
        return self._secrets.get(self._key) is not None

    def invalidate(self) -> None:
        with self._lock:
            self._token = None

    def sign_out(self) -> None:
        with self._lock:
            self._secrets.delete(self._key)
            self._token = None

    def access_token(self) -> str:
        """Raises AuthRequired or ServiceUnavailable."""
        with self._lock:
            if self._token and time.monotonic() < self._token[1]:
                return self._token[0]
            refresh = self._secrets.get(self._key)
            if refresh is None:
                raise AuthRequired("Outlook is not connected")
            return self._keep(self._ask({"grant_type": "refresh_token", "refresh_token": refresh}))

    def _keep(self, answer: dict[str, Any]) -> str:
        """Microsoft gives a new refresh token each time: the newest one is kept."""
        token = answer.get("access_token")
        if not isinstance(token, str):
            raise AuthRequired("Microsoft returned no access token")
        if isinstance(answer.get("refresh_token"), str):
            self._secrets.set(self._key, answer["refresh_token"])
        self._token = (token, time.monotonic() + float(answer.get("expires_in", 3600)) - EARLY)
        return token

    def _ask(self, form: dict[str, str]) -> dict[str, Any]:
        data = {"client_id": self._client_id, "scope": SCOPES, **form}
        try:
            response = self._http.post(f"{AUTHORITY}/token", data=data)
        except httpx.TransportError as exc:
            raise NotSent("Cannot reach Microsoft") from exc
        if response.status_code >= httpx.codes.INTERNAL_SERVER_ERROR or response.status_code in (
            httpx.codes.TOO_MANY_REQUESTS,
            httpx.codes.REQUEST_TIMEOUT,
        ):
            raise NotSent("Microsoft sign-in service unavailable")
        if response.is_success:
            return json_body(response)
        try:
            error = str(response.json().get("error"))
        except (ValueError, AttributeError):
            error = "unknown"
        log.warning("Microsoft sign-in refused: %s", error)  # never the answer itself: it can hold codes
        if form["grant_type"] == "refresh_token" and error == "invalid_grant":
            self._secrets.delete(self._key)
            self._token = None
        raise AuthRequired("Microsoft sign-in expired")

    def authorize(self, open_browser: Callable[[str], object] = webbrowser.open) -> None:
        """Ask for consent in the browser (blocking, up to 5 minutes) and keep the sign-in."""
        if not _CLIENT_ID.fullmatch(self._client_id):
            raise ServiceError(
                "This is not an application ID: it looks like 1a2b3c4d-1a2b-1a2b-1a2b-1a2b3c4d5e6f"
            )
        verifier = random.token_urlsafe(64)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=")
        state = random.token_urlsafe(24)
        with _AnswerServer(state) as server:
            redirect = f"http://localhost:{server.server_port}"
            query = {
                "client_id": self._client_id,
                "response_type": "code",
                "redirect_uri": redirect,
                "response_mode": "query",
                "scope": SCOPES,
                "state": state,
                "prompt": "select_account",
                "code_challenge": challenge.decode(),
                "code_challenge_method": "S256",
            }
            open_browser(f"{AUTHORITY}/authorize?{urlencode(query)}")
            code = server.wait(SIGN_IN_TIMEOUT_S)
        if code is None:
            raise AuthRequired("Microsoft sign-in was not completed")
        form = {"grant_type": "authorization_code", "code": code, "redirect_uri": redirect}
        with self._lock:
            answer = self._ask({**form, "code_verifier": verifier})
            if not answer.get("refresh_token"):
                raise AuthRequired("Microsoft sign-in was not completed")
            self._keep(answer)

    def address(self) -> str:
        """The email address of the account."""
        headers = {"Authorization": f"Bearer {self.access_token()}"}
        me = json_body(send(self._http, "GET", f"{GRAPH}/me", headers=headers))
        return str(me.get("mail") or me.get("userPrincipalName") or "Outlook")


class _AnswerServer(HTTPServer):
    """Waits on this PC for the browser to come back from the sign-in page."""

    def __init__(self, state: str) -> None:
        super().__init__(("127.0.0.1", 0), _AnswerHandler)
        self.state = state
        self.code: str | None = None
        self.finished = False

    def wait(self, seconds: float) -> str | None:
        end = time.monotonic() + seconds
        while not self.finished and (left := end - time.monotonic()) > 0:
            self.timeout = left
            self.handle_request()
        return self.code


class _AnswerHandler(BaseHTTPRequestHandler):
    timeout = 10  # a connection that says nothing does not block the real one

    def do_GET(self) -> None:
        server = cast("_AnswerServer", self.server)
        query = parse_qs(urlsplit(self.path).query)
        ours = random.compare_digest(query.get("state", [""])[0].encode(), server.state.encode())
        if not ours:  # a favicon, or another page trying its luck
            self.send_error(404)
            return
        server.code = query.get("code", [None])[0]
        server.finished = True
        text = (
            "Windar is connected to Outlook. You can close this tab."
            if server.code
            else "The sign-in was not completed. You can close this tab."
        )
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(text.encode())

    def log_message(self, format: str, *args: object) -> None:
        """Nothing: the address holds the sign-in code."""


# ---- time zones ------------------------------------------------------------------------------------


def _iana(name: str | None) -> str:
    """Outlook names zones as Windows does, or as everyone else."""
    if not name:
        return "UTC"
    known = WINDOWS_TO_OLSON.get(name, name)
    return known if known in available_timezones() else "UTC"


@cache
def _windows(zone: str) -> str:
    """A Windows name for the zone: one with the same clock all through this year and the next."""
    if zone in ("UTC", "Etc/UTC"):
        return "UTC"
    first = datetime(datetime.now(UTC).year, 1, 1, 12, tzinfo=UTC)
    days = [first + timedelta(days=n) for n in range(730)]

    def clock(name: str) -> list[timedelta | None]:
        info = ZoneInfo(name)
        return [day.astimezone(info).utcoffset() for day in days]

    wanted = clock(zone)
    exact = next((w for w, name in WINDOWS_TO_OLSON.items() if name == zone), None)
    return exact or next((w for w, name in WINDOWS_TO_OLSON.items() if clock(name) == wanted), zone)


def _local_zone() -> str:
    """The Windows name of this PC's zone."""
    import winreg  # noqa: PLC0415 (Windows only)

    path = r"SYSTEM\CurrentControlSet\Control\TimeZoneInformation"
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as key:
        return str(winreg.QueryValueEx(key, "TimeZoneKeyName")[0]).split("\0")[0]


# ---- translating -----------------------------------------------------------------------------------


def _moment(value: Raw) -> datetime:
    """Graph gives seven decimals, and no offset: asked for in UTC."""
    return datetime.fromisoformat(str(value["dateTime"])[:19]).replace(tzinfo=UTC)


def _from_when(value: Raw, zone: str, all_day: bool) -> Raw:
    moment = _moment(value)
    if all_day:  # midnight, in a zone that may not be UTC
        return {"date": (moment + timedelta(hours=12)).date().isoformat()}
    return {"dateTime": moment.astimezone(ZoneInfo(zone)).isoformat(), "timeZone": zone}


def _to_when(value: Raw, local_zone: str) -> Raw:
    if value.get("date"):
        return {"dateTime": f"{value['date']}T00:00:00", "timeZone": local_zone}
    moment = datetime.fromisoformat(value["dateTime"])
    zone = value.get("timeZone") or "UTC"
    if moment.tzinfo is not None:
        moment = moment.astimezone(ZoneInfo(zone)).replace(tzinfo=None)
    return {"dateTime": moment.isoformat(timespec="seconds"), "timeZone": _windows(zone)}


def _rule(recurring: Raw, zone: ZoneInfo | None) -> str:
    """Outlook's pattern as an RRULE."""
    pattern, span = recurring["pattern"], recurring["range"]
    kind = str(pattern["type"])
    freq = {"daily": "DAILY", "weekly": "WEEKLY"}.get(kind) or (
        "MONTHLY" if kind.endswith("Monthly") else "YEARLY"
    )
    parts = [f"FREQ={freq}"]
    if int(pattern.get("interval") or 1) > 1:
        parts.append(f"INTERVAL={pattern['interval']}")
    days = [_CODES[d] for d in pattern.get("daysOfWeek") or []]
    if kind.endswith("Yearly"):
        parts.append(f"BYMONTH={pattern['month']}")
    if kind == "weekly":
        parts.append("BYDAY=" + ",".join(days))
    elif kind.startswith("absolute"):
        parts.append(f"BYMONTHDAY={pattern['dayOfMonth']}")
    elif kind.startswith("relative"):
        n = _POSITIONS[pattern.get("index") or "first"]
        parts += [f"BYDAY={n}{days[0]}"] if len(days) == 1 else [f"BYDAY={','.join(days)}", f"BYSETPOS={n}"]
    if span.get("type") == "endDate":
        parts.append(f"UNTIL={recurrence.rule_until(date.fromisoformat(span['endDate']), zone)}")
    elif span.get("type") == "numbered":
        parts.append(f"COUNT={span['numberOfOccurrences']}")
    return "RRULE:" + ";".join(parts)


def _recurrence(lines: list[str], start: datetime, zone: ZoneInfo | None) -> Raw | None:
    """An RRULE as Outlook's pattern. `start`: wall-clock time of the first occurrence."""
    rule = recurrence.rule_of(lines)
    if rule is None:
        return None
    parts = recurrence.rule_parts(rule)
    known = {"FREQ", "INTERVAL", "BYDAY", "BYMONTHDAY", "BYMONTH", "BYSETPOS", "UNTIL", "COUNT", "WKST"}
    by_day = [re.fullmatch(r"(-?\d+)?([A-Z]{2})", d) for d in parts.get("BYDAY", "").split(",") if d]
    if not parts.keys() <= known or None in by_day:
        raise ServiceError(_NO_RULE)
    found = [(m[1], _DAYS[m[2]]) for m in by_day if m]
    freq = parts["FREQ"].lower()
    pattern: Raw = {"interval": int(parts.get("INTERVAL", 1))}
    if freq == "daily" and not found:
        pattern["type"] = "daily"
    elif freq == "weekly" and not any(n for n, _ in found):
        days = [day for _, day in found] or [_DAYS[recurrence.weekday(start.date())]]
        pattern |= {"type": "weekly", "daysOfWeek": days, "firstDayOfWeek": "monday"}
    elif freq in ("monthly", "yearly"):
        name = freq.capitalize()
        if found:
            numbers = {n for n, _ in found}
            position = parts.get("BYSETPOS") or (numbers.pop() if len(found) == 1 else None)
            if position is None or int(position) not in _INDEXES:
                raise ServiceError(_NO_RULE)
            index = _INDEXES[int(position)]
            pattern |= {"type": f"relative{name}", "daysOfWeek": [day for _, day in found], "index": index}
        else:
            pattern |= {
                "type": f"absolute{name}",
                "dayOfMonth": int(parts.get("BYMONTHDAY", start.day)),
            }
        if freq == "yearly":
            pattern["month"] = int(parts.get("BYMONTH", start.month))
    else:
        raise ServiceError(_NO_RULE)
    span: Raw = {"type": "noEnd", "startDate": start.date().isoformat()}
    if "UNTIL" in parts:
        last = recurrence.last_day(parts["UNTIL"], zone, start.time())
        span |= {"type": "endDate", "endDate": last.isoformat()}
    elif "COUNT" in parts:
        span |= {"type": "numbered", "numberOfOccurrences": int(parts["COUNT"])}
    return {"pattern": pattern, "range": span}


def _people(raw: Raw, me: str) -> list[Raw]:
    """The guests in Google's format, the organizer and the user marked."""
    listed = [a for a in raw.get("attendees") or [] if isinstance(a, dict)]
    if not listed:
        return []

    def address(of: Raw) -> str:
        return str((of.get("emailAddress") or {}).get("address") or "")

    organizer = raw.get("organizer") or {}
    mine = _ANSWERS.get(str((raw.get("responseStatus") or {}).get("response")), "needsAction")
    found = []
    for a in listed:
        self_, chief = address(a).lower() == me.lower(), address(a).lower() == address(organizer).lower()
        answer = _ANSWERS.get(str((a.get("status") or {}).get("response")), "needsAction")
        found.append(
            {
                "email": address(a),
                "displayName": (a.get("emailAddress") or {}).get("name") or address(a),
                "responseStatus": mine if self_ else answer,
                **({"self": True} if self_ else {}),
                **({"organizer": True} if chief else {}),
                **({"resource": True} if a.get("type") == "resource" else {}),
            }
        )
    if not any(a.get("organizer") for a in found) and address(organizer):
        found.append(
            {
                "email": address(organizer),
                "displayName": (organizer.get("emailAddress") or {}).get("name") or address(organizer),
                "responseStatus": "accepted",
                "organizer": True,
                **({"self": True} if raw.get("isOrganizer") else {}),
            }
        )
    if not any(a.get("self") for a in found):  # invited by another of their addresses
        found.append({"email": me, "displayName": me, "responseStatus": mine, "self": True})
    return found


def to_google(raw: Raw, me: str) -> Raw:
    zone = _iana(raw.get("originalStartTimeZone"))
    all_day = bool(raw.get("isAllDay"))
    minutes = raw.get("reminderMinutesBeforeStart")
    alerts = [{"method": "popup", "minutes": int(minutes or 0)}] if raw.get("isReminderOn") else []
    event: Raw = {
        "id": quote(str(raw["id"]), safe=""),
        "etag": raw.get("@odata.etag"),
        "status": "cancelled" if raw.get("isCancelled") else "confirmed",
        "summary": raw.get("subject") or "",
        "location": (raw.get("location") or {}).get("displayName") or "",
        "description": ((raw.get("body") or {}).get("content") or "").strip(),
        "start": _from_when(raw["start"], zone, all_day),
        "end": _from_when(raw["end"], zone, all_day),
        "reminders": {"useDefault": False, "overrides": alerts},
        "organizer": {"self": bool(raw.get("isOrganizer", True))},
        "attendees": _people(raw, me),
    }
    join = (raw.get("onlineMeeting") or {}).get("joinUrl")
    if raw.get("isOnlineMeeting") or join:
        event["conferenceData"] = {"entryPoints": [{"entryPointType": "video", "uri": join}]}
    if raw.get("seriesMasterId"):
        event["recurringEventId"] = quote(str(raw["seriesMasterId"]), safe="")
        if raw.get("originalStart"):
            when = {"dateTime": raw["originalStart"]}
            event["originalStartTime"] = _from_when(when, zone, all_day)
    if raw.get("recurrence"):
        event["recurrence"] = [_rule(raw["recurrence"], None if all_day else ZoneInfo(zone))]
    return event


def _from_google(body: Raw, start: Raw, local_zone: str) -> Raw:
    """What a body in Google's format says, for Graph. `start`: of the event, for its repetition."""
    out: Raw = {}
    if "summary" in body:
        out["subject"] = body["summary"]
    if "location" in body:
        out["location"] = {"displayName": body["location"] or ""}
    if "description" in body:
        out["body"] = {"contentType": "text", "content": body["description"] or ""}
    if "start" in body:
        out |= {
            "isAllDay": bool(body["start"].get("date")),
            "start": _to_when(body["start"], local_zone),
            "end": _to_when(body["end"], local_zone),
        }
    if "reminders" in body:
        minutes = [r["minutes"] for r in body["reminders"].get("overrides") or []]
        out["isReminderOn"] = bool(minutes)
        if minutes:
            out["reminderMinutesBeforeStart"] = minutes[0]

    if "attendees" in body:
        out["attendees"] = [
            {
                "emailAddress": {"address": a["email"], "name": a.get("displayName") or a["email"]},
                "type": "resource" if a.get("resource") else "required",
            }
            for a in body["attendees"]
            if not a.get("self") and not a.get("organizer")
        ]
    if "recurrence" in body:
        all_day = bool(start.get("date"))
        zone = ZoneInfo(start.get("timeZone") or "UTC")
        text = f"{start['date']}T00:00:00" if all_day else start["dateTime"]
        moment = datetime.fromisoformat(text)
        clock = moment.astimezone(zone).replace(tzinfo=None) if moment.tzinfo else moment
        out["recurrence"] = _recurrence(body["recurrence"] or [], clock, None if all_day else zone)
    return out


# ---- requests --------------------------------------------------------------------------------------


class GraphApi:
    keeps_deleted = False
    refuses_doubles = False
    default_alerts: tuple[int, ...] | None = (15,)

    def __init__(
        self,
        token: Callable[[], str],
        address: str,
        http: httpx.Client | None = None,
        local_zone: Callable[[], str] = _local_zone,
    ) -> None:
        self._token = token
        self._me = address
        self._http = http or httpx.Client(timeout=TIMEOUT)
        self._local_zone = local_zone

    def close(self) -> None:
        self._http.close()

    def _send(self, method: str, url: str, **kwargs: Any) -> httpx.Response:  # noqa: ANN401
        headers = {
            "Authorization": f"Bearer {self._token()}",
            "Prefer": 'outlook.timezone="UTC", IdType="ImmutableId", outlook.body-content-type="text"',
            **kwargs.pop("headers", {}),
        }
        return send(self._http, method, url, headers=headers, **kwargs)

    def _pages(self, url: str, params: dict[str, Any]) -> Iterator[Raw]:
        body = json_body(self._send("GET", url, params=params))
        while True:
            yield from cast("list[Raw]", body.get("value", []))
            following = body.get("@odata.nextLink")
            if not following:
                return
            if not str(following).startswith(f"{GRAPH}/"):  # the token goes nowhere else
                raise ServiceError("Outlook answered with an unexpected address")
            body = json_body(self._send("GET", following))

    @staticmethod
    def _event(event_id: str) -> str:
        return f"{GRAPH}/me/events/{event_id}"  # already percent-encoded

    @staticmethod
    def _calendar(calendar_id: str) -> str:
        return f"{GRAPH}/me/calendars/{quote(calendar_id, safe='')}"

    def _shown(self, raw: Raw) -> Raw:
        return to_google(raw, self._me)

    def calendars(self) -> Iterator[Raw]:
        for raw in self._pages(f"{GRAPH}/me/calendars", {"$top": 100}):
            color = raw.get("hexColor") or _COLORS.get(str(raw.get("color")), "#0a84ff")
            yield {
                "id": raw["id"],
                "summary": raw.get("name") or "Outlook",
                "backgroundColor": color,
                "accessRole": "writer" if raw.get("canEdit") else "reader",
                "defaultReminders": [{"method": "popup", "minutes": 15}],
                "selected": True,
            }

    def events(self, calendar_id: str, since: datetime, until: datetime, query: str = "") -> Iterable[Raw]:
        if query:  # Outlook has no search by date: look through what is near
            now = datetime.now(UTC)
            since, until = max(since, now - SEARCH_SPAN), min(until, now + SEARCH_SPAN)
        if since >= until:
            return
        params = {
            "startDateTime": since.astimezone(UTC).isoformat(),
            "endDateTime": until.astimezone(UTC).isoformat(),
            "$select": _FIELDS,
            "$orderby": "start/dateTime",
            "$top": 250,
        }
        words = query.casefold().split()
        for raw in self._pages(f"{self._calendar(calendar_id)}/calendarView", params):
            event = self._shown(raw)
            people = " ".join(f"{a['email']} {a['displayName']}" for a in event["attendees"])
            text = " ".join([event["summary"], event["location"], event["description"], people]).casefold()
            if all(word in text for word in words):
                yield event

    def get(self, calendar_id: str, event_id: str) -> Raw:
        if not _KEY.fullmatch(event_id):
            return self._shown(
                json_body(self._send("GET", self._event(event_id), params={"$select": _FIELDS}))
            )
        made = f"ep/id eq '{_KEY_PROPERTY}' and ep/value eq '{event_id}'"
        params = {"$filter": f"singleValueExtendedProperties/Any(ep: {made})", "$select": _FIELDS}
        found = next(self._pages(f"{self._calendar(calendar_id)}/events", params), None)
        if found is None:
            raise NotFound("No event with this key")
        return self._shown(found)

    def insert(self, calendar_id: str, body: Raw, *, notify: bool) -> Raw:
        if body.get("attendees") and not notify:
            raise ServiceError(ALWAYS_EMAILS)
        if body.get("attachments"):
            raise ServiceError(NO_ATTACHMENTS)
        sent = {
            **_from_google(body, body["start"], self._local_zone()),
            "transactionId": body["id"],
            "singleValueExtendedProperties": [{"id": _KEY_PROPERTY, "value": body["id"]}],
        }
        return self._shown(json_body(self._send("POST", f"{self._calendar(calendar_id)}/events", json=sent)))

    def patch(self, calendar_id: str, raw: Raw, body: Raw, *, notify: bool) -> Raw:
        answered = _my_answer(raw, body)
        if answered:
            return self._answer(calendar_id, raw, body, answered)
        others = [
            a for a in [*(raw.get("attendees") or []), *(body.get("attendees") or [])] if not a.get("self")
        ]
        if others and not notify and body.keys() - {"reminders"}:
            raise ServiceError(ALWAYS_EMAILS)
        sent = _from_google(body, body.get("start") or raw["start"], self._local_zone())
        match = {"If-Match": str(raw["etag"])} if raw.get("etag") else {}
        try:
            saved = json_body(self._send("PATCH", self._event(raw["id"]), json=sent, headers=match))
        except Forbidden as exc:
            raise Forbidden("Only the organizer of this event can change it.") from exc
        return self._shown(saved)

    def _answer(self, calendar_id: str, raw: Raw, body: Raw, answer: str) -> Raw:
        if answer not in _ACTIONS:
            raise ServiceError("Outlook cannot take back an answer. Answer again instead.")
        self._send("POST", f"{self._event(raw['id'])}/{_ACTIONS[answer]}", json={"sendResponse": True})
        if answer == "declined":  # Outlook takes it out of the calendar
            return {**raw, "attendees": body["attendees"]}
        now = self.get(calendar_id, raw["id"])
        return {**now, "attendees": body["attendees"]}  # Outlook notes the answer a little later

    def delete(self, calendar_id: str, event_id: str, *, notify: bool) -> None:
        self._send("DELETE", self._event(event_id))

    def move(self, calendar_id: str, event_id: str, destination: str) -> Raw:
        raise ServiceError(NO_MOVE)

    def kept(self, calendar_id: str, event_id: str, *, notify: bool) -> Raw | None:
        """Called before deleting. An event with guests does not come back: they would be invited anew."""
        raw = self.get(calendar_id, event_id)
        if raw["attendees"]:
            if raw["organizer"]["self"] and not notify:
                raise ServiceError(ALWAYS_EMAILS)
            return None
        names = ("summary", "location", "description", "start", "end", "reminders", "recurrence")
        return {"id": random.token_hex(16), **{name: raw[name] for name in names if raw.get(name)}}

    def recreate(self, calendar_id: str, kept: Raw) -> Raw:
        return self.insert(calendar_id, kept, notify=False)

    def busy(self, emails: list[str], start: datetime, end: datetime) -> Busy:
        raise ServiceError(NO_FREE_BUSY_HERE)


def _my_answer(raw: Raw, body: Raw) -> str | None:
    """The user's new answer, if that is what `body` changes."""

    def mine(event: Raw) -> str | None:
        return next((a.get("responseStatus") for a in event.get("attendees") or [] if a.get("self")), None)

    return mine(body) if "attendees" in body and mine(body) not in (None, mine(raw)) else None
