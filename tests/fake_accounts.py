"""Small in-memory Outlook (Microsoft Graph) and iCloud (CalDAV) servers."""

import json
import re
from collections.abc import Iterator
from copy import deepcopy
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from urllib.parse import unquote
from zoneinfo import ZoneInfo

import httpx
import icalendar
import recurring_ical_events
from dateutil.rrule import rrulestr
from icalendar.timezone.windows_to_olson import WINDOWS_TO_OLSON

from fake_services import FakeServer, Raw

OUTLOOK_CALENDAR = "AAMk/cal=="
ME = "me@example.com"
_CODES = {"monday": "MO", "tuesday": "TU", "wednesday": "WE", "thursday": "TH", "friday": "FR"} | {
    "saturday": "SA",
    "sunday": "SU",
}


def _utc(when: Raw) -> datetime:
    """Outlook takes Windows names of zones; anything else is a mistake of ours."""
    name = when["timeZone"]
    zone = UTC if name == "UTC" else ZoneInfo(WINDOWS_TO_OLSON[name])
    assert "+" not in when["dateTime"]
    return datetime.fromisoformat(when["dateTime"]).replace(tzinfo=zone).astimezone(UTC)


class OutlookServer(FakeServer):
    def __init__(self) -> None:
        super().__init__()
        self.events: dict[str, Raw] = {}
        self.changed: dict[str, Raw | None] = {}
        """Occurrences changed on their own, or taken out (None)."""
        self.answers: list[tuple[str, str]] = []
        self._version = 0

    def handle(self, request: httpx.Request) -> httpx.Response:  # noqa: PLR0911, PLR0912
        assert request.headers["Authorization"] == "Bearer t"
        assert 'IdType="ImmutableId"' in request.headers["Prefer"]
        path = [unquote(p) for p in request.url.raw_path.decode().split("?")[0].split("/")][3:]
        body = json.loads(request.content) if request.content else {}
        if path == ["calendars"]:
            calendar = {"id": OUTLOOK_CALENDAR, "name": "Work", "color": "lightTeal", "canEdit": True}
            return httpx.Response(200, json={"value": [{**calendar, "hexColor": ""}]})
        if path[0] == "calendars":
            assert path[1] == OUTLOOK_CALENDAR
            if path[2] == "calendarView":
                return httpx.Response(200, json={"value": self._view(request.url.params)})
            if request.method == "GET":
                key = re.search(r"ep/value eq '(\w+)'", request.url.params["$filter"])
                assert key
                found = [e for e in self.events.values() if e["key"] == key[1]]
                return httpx.Response(200, json={"value": [self._out(e) for e in found]})
            assert all(p["id"].startswith("String {") for p in body["singleValueExtendedProperties"])
            return httpx.Response(201, json=self._out(self._save(self._new(body))))
        event_id, action = path[1], path[2:]
        raw = self._find(event_id)
        if raw is None:
            return httpx.Response(404)
        if action:
            assert body == {"sendResponse": True}
            self.answers.append((event_id, action[0]))
            if action[0] == "decline":
                del self.events[event_id]
            else:
                raw["responseStatus"] = {"response": {"accept": "accepted"}.get(action[0], f"{action[0]}ed")}
            return httpx.Response(202)
        if request.method == "GET":
            return httpx.Response(200, json=self._out(raw))
        if request.method == "DELETE":
            if event_id in self.events:
                del self.events[event_id]
            else:
                self.changed[event_id] = None
            return httpx.Response(204)
        if request.headers.get("If-Match") != raw["@odata.etag"]:
            return httpx.Response(412)
        return httpx.Response(200, json=self._out(self._save({**raw, **self._timed(body)})))

    def _new(self, body: Raw) -> Raw:
        number = len(self.requests)
        key = body.pop("singleValueExtendedProperties")[0]["value"]
        assert body.pop("transactionId") == key
        return {
            "isReminderOn": True,
            "reminderMinutesBeforeStart": 15,
            "isOrganizer": True,
            "organizer": {"emailAddress": {"address": ME, "name": "Me"}},
            "responseStatus": {"response": "organizer"},
            **self._timed(body),
            "id": f"AAkA_{number}==",
            "key": key,
        }

    @staticmethod
    def _timed(body: Raw) -> Raw:
        if "start" not in body:
            return body
        times = {name: _utc(body[name]) for name in ("start", "end")}
        if body["isAllDay"]:
            assert all(body[name]["dateTime"].endswith("T00:00:00") for name in times)
        return {**body, **times, "originalStartTimeZone": body["start"]["timeZone"]}

    def _save(self, raw: Raw) -> Raw:
        self._version += 1
        saved = {**raw, "@odata.etag": f'W/"{self._version}"'}
        if raw.get("seriesMasterId"):
            self.changed[raw["id"]] = saved
        else:
            if raw.get("recurrence"):
                zone = ZoneInfo(WINDOWS_TO_OLSON.get(raw["originalStartTimeZone"], "UTC"))
                assert raw["recurrence"]["range"]["startDate"] == f"{raw['start'].astimezone(zone):%Y-%m-%d}"
            self.events[raw["id"]] = saved
        return saved

    def _find(self, event_id: str) -> Raw | None:
        if event_id in self.events:
            return self.events[event_id]
        master = self.events.get(event_id.partition("~")[0])
        found = self._instances(master) if master and master.get("recurrence") else []
        return next((i for i in found if i["id"] == event_id), None)

    def _instances(self, master: Raw) -> Iterator[Raw]:
        """The occurrences of a series, at most 100."""
        pattern, span = master["recurrence"]["pattern"], master["recurrence"]["range"]
        zone = ZoneInfo(WINDOWS_TO_OLSON.get(master["originalStartTimeZone"], "UTC"))
        first = master["start"].astimezone(zone).replace(tzinfo=None)
        freq = {"daily": "DAILY", "weekly": "WEEKLY", "absoluteMonthly": "MONTHLY"}[pattern["type"]]
        rule = f"FREQ={freq};INTERVAL={pattern['interval']}"
        if pattern["type"] == "weekly":
            assert pattern["firstDayOfWeek"]
            rule += ";BYDAY=" + ",".join(_CODES[d] for d in pattern["daysOfWeek"])
        if span["type"] == "numbered":
            rule += f";COUNT={span['numberOfOccurrences']}"
        last = date.fromisoformat(span["endDate"]) if span["type"] == "endDate" else date.max
        for n, at in enumerate(rrulestr(rule, dtstart=first)):
            if n >= 100 or at.date() > last:
                return
            start = at.replace(tzinfo=zone).astimezone(UTC)
            item_id = f"{master['id']}~{at:%Y%m%d}"
            if item_id in self.changed:
                changed = self.changed[item_id]
                if changed:
                    yield changed
                continue
            yield {
                **{k: v for k, v in master.items() if k != "recurrence"},
                "id": item_id,
                "start": start,
                "end": start + (master["end"] - master["start"]),
                "seriesMasterId": master["id"],
                "originalStart": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
            }

    def _view(self, params: httpx.QueryParams) -> list[Raw]:
        since, until = (datetime.fromisoformat(params[k]) for k in ("startDateTime", "endDateTime"))
        assert until - since <= timedelta(days=1825)  # Outlook's limit
        every = [
            i for e in self.events.values() for i in (self._instances(e) if e.get("recurrence") else [e])
        ]
        inside = [e for e in every if e["end"] > since and e["start"] < until]
        return [self._out(e) for e in sorted(inside, key=lambda e: e["start"])]

    @staticmethod
    def _out(raw: Raw) -> Raw:
        out = deepcopy({k: v for k, v in raw.items() if k != "key"})
        for name in ("start", "end"):
            out[name] = {"dateTime": f"{raw[name]:%Y-%m-%dT%H:%M:%S}.0000000", "timeZone": "UTC"}
        return out


HOME = "https://p12-caldav.icloud.com/123/calendars/"
ICLOUD_CALENDAR = f"{HOME}home/"


class ICloudServer(FakeServer):
    def __init__(self) -> None:
        super().__init__()
        self.files: dict[str, tuple[bytes, str]] = {}
        self.password = "abcd-efgh"  # noqa: S105
        self._version = 0

    def handle(self, request: httpx.Request) -> httpx.Response:  # noqa: PLR0911
        assert request.url.scheme == "https" and request.url.host.endswith(".icloud.com")
        expected = httpx.BasicAuth(ME, self.password)
        wanted = next(expected.auth_flow(httpx.Request("GET", "https://x"))).headers["Authorization"]
        if request.headers["Authorization"] != wanted:
            return httpx.Response(401)
        if request.method in ("PROPFIND", "REPORT"):
            return self._answer(request)
        name = unquote(request.url.path.rpartition("/")[2])
        text, etag = self.files.get(name, (b"", ""))
        if request.method == "PUT":
            if (request.headers.get("If-None-Match") == "*" and etag) or (
                "If-Match" in request.headers and request.headers["If-Match"] != etag
            ):
                return httpx.Response(412)
            icalendar.Calendar.from_ical(request.content)
            self._version += 1
            self.files[name] = (request.content, f'"{self._version}"')
            return httpx.Response(204 if etag else 201)
        if not etag:
            return httpx.Response(404)
        if request.method == "DELETE":
            del self.files[name]
            return httpx.Response(204)
        return httpx.Response(200, content=text, headers={"ETag": etag, "Content-Type": "text/calendar"})

    def _answer(self, request: httpx.Request) -> httpx.Response:
        asked, found = request.content.decode(), ""
        if "current-user-principal" in asked:
            found = _item(
                "/", "<current-user-principal><href>/123/principal/</href></current-user-principal>"
            )
        elif "calendar-home-set" in asked:
            found = _item(
                "/123/principal/",
                f"<C:calendar-home-set><href>{HOME}</href></C:calendar-home-set>"
                f"<C:calendar-user-address-set><href>mailto:{ME}</href></C:calendar-user-address-set>",
            )
        elif request.method == "PROPFIND":
            kind = "<resourcetype><collection/><C:calendar/></resourcetype>"
            holds = "<C:supported-calendar-component-set><C:comp name='{}'/>"
            holds += "</C:supported-calendar-component-set>"
            color = "<A:calendar-color>#FF2968FF</A:calendar-color>"
            found = _item("/123/calendars/", "<resourcetype><collection/></resourcetype>")
            home = f"<displayname>Home</displayname>{kind}{holds.format('VEVENT')}{color}"
            found += _item("/123/calendars/home/", home)
            found += _item("/123/calendars/tasks/", f"{kind}{holds.format('VTODO')}")
        else:
            spans = re.search(r'start="(\w+)" end="(\w+)"', asked)
            assert spans
            since, until = (
                datetime.strptime(s, "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC) for s in spans.groups()
            )
            for name, (text, etag) in self.files.items():
                if recurring_ical_events.of(icalendar.Calendar.from_ical(text)).between(since, until):
                    data = f"<C:calendar-data><![CDATA[{text.decode()}]]></C:calendar-data>"
                    found += _item(f"/123/calendars/home/{name}", f"<getetag>{etag}</getetag>{data}")
        xml = f'<multistatus xmlns="DAV:" xmlns:C="urn:ietf:params:xml:ns:caldav" xmlns:A="{_APPLE}">'
        return httpx.Response(207, text=f"{xml}{found}</multistatus>")

    def events(self) -> list[Any]:
        return [
            e for text, _ in self.files.values() for e in icalendar.Calendar.from_ical(text).walk("VEVENT")
        ]


_APPLE = "http://apple.com/ns/ical/"


def _item(href: str, properties: str) -> str:
    status = "<status>HTTP/1.1 200 OK</status>"
    return f"<response><href>{href}</href><propstat><prop>{properties}</prop>{status}</propstat></response>"


def at(day: int, hour: int) -> datetime:
    return datetime.combine(date(2026, 12, day), time(hour), ZoneInfo("Europe/Vienna"))
