"""Small in-memory Google Calendar and Todoist, to check whole changes: made, sent late, undone."""

import json
import re
from collections.abc import Iterator
from copy import deepcopy
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from urllib.parse import unquote
from zoneinfo import ZoneInfo

import httpx
from dateutil.rrule import rrulestr

Raw = dict[str, Any]


class FakeServer:
    """`offline`: requests do not arrive. `lose_answers`: this many writes are handled, but the answer is
    lost, after `answer_first` others."""

    def __init__(self) -> None:
        self.offline = False
        self.lose_answers = 0
        self.answer_first = 0
        self.writes = 0
        self.requests: list[httpx.Request] = []

    def client(self) -> httpx.Client:
        return httpx.Client(transport=httpx.MockTransport(self._receive))

    def _receive(self, request: httpx.Request) -> httpx.Response:
        if self.offline:
            raise httpx.ConnectError("offline")
        self.requests.append(request)
        response = self.handle(request)
        if request.method == "GET":
            return response
        self.writes += 1
        if self.answer_first:
            self.answer_first -= 1
        elif self.lose_answers:
            self.lose_answers -= 1
            raise httpx.ReadTimeout("no answer")
        return response

    def handle(self, request: httpx.Request) -> httpx.Response:
        raise NotImplementedError


def _ok(body: Raw) -> httpx.Response:
    return httpx.Response(200, json=deepcopy(body))


class GoogleServer(FakeServer):
    def __init__(self) -> None:
        super().__init__()
        self.calendars: dict[str, dict[str, Raw]] = {"c": {}, "d": {}}
        self.busy: dict[str, list[dict[str, str]]] = {}
        self.emails: list[tuple[str, str]] = []
        """(method, event id) of the writes the guests were told about."""
        self._version = 0

    def handle(self, request: httpx.Request) -> httpx.Response:  # noqa: PLR0911
        path = [unquote(p) for p in request.url.raw_path.decode().split("?")[0].split("/")]
        if path[-1] == "calendarList":
            items = [{"id": c, "summary": c, "accessRole": "owner", "selected": True} for c in self.calendars]
            return _ok({"items": items})
        if path[-1] == "freeBusy":
            asked = [i["id"] for i in json.loads(request.content)["items"]]
            found: Raw = {i: {"busy": self.busy[i]} for i in asked if i in self.busy}
            return _ok({"calendars": {i: found.get(i, {"errors": [{"reason": "notFound"}]}) for i in asked}})
        calendar_id = path[4]
        events, rest = self.calendars[calendar_id], path[6:]
        params = request.url.params
        body = json.loads(request.content) if request.content else {}
        if not rest:
            if request.method == "GET":
                return _ok({"items": list(self._listed(calendar_id, params))})
            if body["id"] in events:
                return httpx.Response(409)
            self._told("POST", body["id"], params)
            return _ok(self._save(calendar_id, {"status": "confirmed", "organizer": {"self": True}, **body}))
        raw = self._find(calendar_id, rest[0])
        if raw is None:
            return httpx.Response(404)
        if rest[1:] == ["move"]:
            del events[rest[0]]
            return _ok(self._save(params["destination"], raw))
        if request.method == "GET":
            return _ok(raw)
        if request.method == "DELETE":
            if raw["status"] == "cancelled":
                return httpx.Response(410)
            self._told("DELETE", rest[0], params)
            self._save(calendar_id, {**raw, "status": "cancelled"})
            return httpx.Response(204)
        if request.headers.get("If-Match", raw["etag"]) != raw["etag"]:
            return httpx.Response(412)
        self._told("PATCH", rest[0], params)
        return _ok(self._save(calendar_id, _patched(raw, body)))

    def _told(self, method: str, event_id: str, params: httpx.QueryParams) -> None:
        if params.get("sendUpdates") == "all":
            self.emails.append((method, event_id))

    def _save(self, calendar_id: str, raw: Raw) -> Raw:
        self._version += 1
        saved = {**raw, "etag": f'"{self._version}"'}
        conference = saved.get("conferenceData") or {}
        if "createRequest" in conference:
            saved["hangoutLink"] = "https://meet.google.com/abc-defg-hij"
            saved["conferenceData"] = {"conferenceId": "abc-defg-hij"}
        elif not conference:
            saved.pop("hangoutLink", None)
            saved.pop("conferenceData", None)
        self.calendars[calendar_id][raw["id"]] = saved
        return saved

    def _find(self, calendar_id: str, event_id: str) -> Raw | None:
        events = self.calendars[calendar_id]
        if event_id in events:
            return events[event_id]
        master = events.get(event_id.rpartition("_")[0])
        if master is None or master["status"] == "cancelled":
            return None
        return next((i for i in self._instances(master) if i["id"] == event_id), None)

    def _instances(self, master: Raw) -> Iterator[Raw]:
        """The occurrences of a series, at most 200."""
        all_day = "date" in master["start"]
        zone = ZoneInfo(master["start"].get("timeZone", "UTC"))
        first, last = (_clock(master[k], zone) for k in ("start", "end"))
        rule = re.sub(
            r"UNTIL=(\d{8}T\d{6})Z",
            lambda m: (
                "UNTIL="
                + datetime.strptime(m[1], "%Y%m%dT%H%M%S")
                .replace(tzinfo=UTC)
                .astimezone(zone)
                .strftime("%Y%m%dT%H%M%S")
            ),
            next(x for x in master["recurrence"] if x.startswith("RRULE")),
        )
        for n, start in enumerate(rrulestr(rule, dtstart=first)):
            if n >= 200:
                return
            stamp = (
                start.strftime("%Y%m%d")
                if all_day
                else start.replace(tzinfo=zone).astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
            )
            shape = {k: v for k, v in master.items() if k != "recurrence"}
            when = {"start": start, "end": start + (last - first)}
            times = {
                k: {"date": v.date().isoformat()}
                if all_day
                else {"dateTime": v.replace(tzinfo=zone).isoformat(), "timeZone": zone.key}
                for k, v in when.items()
            }
            yield {
                **shape,
                **times,
                "id": f"{master['id']}_{stamp}",
                "recurringEventId": master["id"],
                "originalStartTime": times["start"],
            }

    def _listed(self, calendar_id: str, params: httpx.QueryParams) -> Iterator[Raw]:
        since, until = (datetime.fromisoformat(params[k]) for k in ("timeMin", "timeMax"))
        events = self.calendars[calendar_id]
        for raw in list(events.values()):
            found = self._instances(raw) if raw.get("recurrence") else [raw]
            if raw["status"] == "cancelled":
                continue
            for item in found:
                shown = events.get(item["id"], item)  # an occurrence changed on its own
                if raw.get("recurringEventId"):
                    continue
                zone = ZoneInfo(shown["start"].get("timeZone") or "UTC")
                start, end = (_clock(shown[k], zone).replace(tzinfo=zone) for k in ("start", "end"))
                if shown["status"] != "cancelled" and end > since and start < until:
                    text = json.dumps(shown).casefold()
                    if all(word in text for word in params.get("q", "").casefold().split()):
                        yield shown


def _clock(when: Raw, zone: ZoneInfo) -> datetime:
    if when.get("date"):
        return datetime.combine(date.fromisoformat(when["date"]), time())
    moment = datetime.fromisoformat(when["dateTime"])
    return moment.astimezone(zone).replace(tzinfo=None) if moment.tzinfo else moment


def _patched(raw: Raw, change: Raw) -> Raw:
    result = {**raw}
    for key, value in change.items():
        if key in ("start", "end"):
            result[key] = {k: v for k, v in {**raw[key], **value}.items() if v is not None}
        elif value is None or value == []:
            result.pop(key, None)
        else:
            result[key] = value
    return result


class TodoistServer(FakeServer):
    def __init__(self) -> None:
        super().__init__()
        self.tasks: dict[str, Raw] = {}
        self.history: list[Raw] = []
        self.free = False
        """A free account: it refuses durations."""
        self._done: dict[str, dict[str, str]] = {}  # uuid of the commands already run
        self._count = 0

    def add(self, **values: Any) -> str:
        self._count += 1
        task_id = f"t{self._count}"
        self.tasks[task_id] = {
            "id": task_id,
            "content": "Task",
            "description": "",
            "priority": 1,
            "labels": [],
            "project_id": "inbox",
            "section_id": None,
            "parent_id": None,
            "checked": False,
            "due": None,
            **values,
        }
        return task_id

    def handle(self, request: httpx.Request) -> httpx.Response:  # noqa: PLR0911, PLR0912
        path = request.url.path.removeprefix("/api/v1").strip("/").split("/")
        body = json.loads(request.content) if request.content else {}
        params = request.url.params
        if path == ["sync"]:
            return self._sync(body["commands"])
        if path == ["labels"]:
            return _ok({"results": [{"id": "1", "name": "uni"}]})
        if path[:2] == ["tasks", "completed"]:
            return _ok({"items": self._completed(params) if path[2] == "by_completion_date" else []})
        if path == ["tasks"]:
            parent = params.get("parent_id")
            open_tasks = [t for t in self.tasks.values() if not t["checked"]]
            return _ok({"results": [t for t in open_tasks if parent in (None, t["parent_id"])]})
        task = self.tasks.get(path[1])
        if task is None:
            return httpx.Response(404)
        if request.method == "GET":
            return _ok(task)
        if request.method == "DELETE":
            self._delete(task["id"])
            return httpx.Response(204)
        action = path[2] if len(path) > 2 else "update"
        if action == "close":
            due = task["due"]
            if due and due.get("is_recurring"):
                later = datetime.fromisoformat(due["date"]) + timedelta(days=7)
                task["due"] = {**due, "date": later.isoformat()[: len(due["date"])]}
            else:
                task["checked"] = True
        elif action == "reopen":
            task["checked"] = False
        elif action == "move":
            task.update({"section_id": None, "parent_id": None, **body})
        else:
            if "due_date" in body:
                task["due"] = {
                    "date": body.pop("due_date"),
                    "is_recurring": False,
                    "string": "",
                    "lang": "en",
                }
            if body.pop("due_string", None) == "no date":
                task["due"] = None
            task.update(body)
        return _ok(task)

    def _completed(self, params: httpx.QueryParams) -> list[Raw]:
        return [t for t in self.history if params["since"] <= t["completed_at"] < params["until"]]

    def _delete(self, task_id: str) -> None:
        del self.tasks[task_id]
        for child in [t for t in self.tasks.values() if t["parent_id"] == task_id]:
            self._delete(child["id"])

    def _sync(self, commands: list[Raw]) -> httpx.Response:
        status: dict[str, Any] = {}
        mapping: dict[str, str] = {}
        for command in commands:
            args = dict(command["args"])
            if self.free and "duration" in args:
                status[command["uuid"]] = {"error": "Premium only feature", "error_code": 32}
                continue
            if command["uuid"] not in self._done:
                made: dict[str, str] = {}
                if command["type"] == "item_add":
                    args["parent_id"] = mapping.get(str(args.get("parent_id")), args.get("parent_id"))
                    made = {command["temp_id"]: self.add(**args)}
                else:
                    self.tasks[args.pop("id")].update(args)
                self._done[command["uuid"]] = made
            status[command["uuid"]] = "ok"
            mapping |= self._done[command["uuid"]]
        return _ok({"sync_status": status, "temp_id_mapping": mapping})
