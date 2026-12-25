"""Todoist API v1 (https://developer.todoist.com/api/v1/): read, add, change, complete and delete tasks."""

import logging
import re
import uuid
from collections.abc import Callable, Iterator
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from typing import Any, ClassVar, Protocol, cast
from urllib.parse import quote

import httpx

from ..models import DATE_LENGTH, NewTask, Project, Section, Task
from . import journal
from .browser_auth import BrowserAuth
from .errors import AuthRequired, Conflict, NotFound, ServiceError, ServiceUnavailable, check_conflict
from .http import TIMEOUT, json_body, parse_each, send
from .steps import Step, Steps

log = logging.getLogger(__name__)

BASE_URL = "https://api.todoist.com/api/v1"
_CHANGE = "data:read_write"
PAGE_SIZE = 200  # API maximum for /tasks
COMPLETED_WINDOW = timedelta(weeks=6)  # API maximum for /tasks/completed/by_due_date
HISTORY_WINDOW = timedelta(days=89)  # API maximum for /tasks/completed/by_completion_date: 3 months
HISTORY_WINDOWS = 20
"""How far back the history goes, in windows (about five years)."""
HISTORY_GAP = 4
"""It also ends after this many empty windows in a row (about a year)."""
DEFAULT_COLOR = "#808080"  # charcoal: Todoist's choice for unknown colors
# https://developer.todoist.com/api/v1/ (Colors)
COLORS = {
    "berry_red": "#B8255F",
    "red": "#DC4C3E",
    "orange": "#C77100",
    "yellow": "#B29104",
    "olive_green": "#949C31",
    "lime_green": "#65A33A",
    "green": "#369307",
    "mint_green": "#42A393",
    "teal": "#148FAD",
    "sky_blue": "#319DC0",
    "light_blue": "#6988A4",
    "blue": "#4180FF",
    "grape": "#692EC2",
    "violet": "#CA3FEE",
    "lavender": "#A4698C",
    "magenta": "#E05095",
    "salmon": "#C9766F",
    "charcoal": "#808080",
    "grey": "#999999",
    "taupe": "#8F7A69",
}
_COLOR_IDS = {30 + i: name for i, name in enumerate(COLORS)}


def parse_due(due: dict[str, Any]) -> tuple[date, datetime | None]:
    """Todoist due.date is 'YYYY-MM-DD', floating 'YYYY-MM-DDTHH:MM:SS[.ffffff]' (local time),
    or fixed-zone '...Z' (UTC). Returns the local day and, when there is a time, the aware instant."""
    raw = str(due["date"])
    if len(raw) == DATE_LENGTH:
        return date.fromisoformat(raw), None
    # astimezone() converts UTC to local time, and reads a naive (floating) time as local time.
    local = datetime.fromisoformat(raw).astimezone()
    return local.date(), local


def parse_task(raw: dict[str, Any]) -> Task | None:
    if raw.get("is_deleted"):
        return None
    due = raw.get("due") or None
    day, moment = parse_due(due) if due else (None, None)
    recurring = bool(due and due.get("is_recurring"))
    priority = raw.get("priority", 1)
    return Task(
        id=str(raw["id"]),
        content=str(raw.get("content", "")),
        due=day,
        due_time=moment,
        completed=bool(raw.get("checked")) or raw.get("completed_at") is not None,
        priority=priority if priority in (1, 2, 3, 4) else 1,
        project_id=_optional_id(raw.get("project_id")),
        section_id=_optional_id(raw.get("section_id")),
        description=str(raw.get("description") or "") or None,
        labels=_labels(raw),
        parent_id=_optional_id(raw.get("parent_id")),
        recurring=recurring,
        due_string=_rule_text(due) if due and recurring else None,
        duration_minutes=_minutes(raw.get("duration")),
    )


def _minutes(duration: object) -> int | None:
    """Whole days are not a length for the time grid."""
    if not isinstance(duration, dict) or duration.get("unit") != "minute":
        return None
    return int(duration.get("amount") or 0) or None


def _labels(raw: dict[str, Any]) -> list[str]:
    return [str(label) for label in raw.get("labels") or [] if label]


_TIME_AT_END = re.compile(
    r"\s+(?:at\s+\d{1,2}(?::\d{2})?\s*(?:am|pm)?|\d{1,2}:\d{2}\s*(?:am|pm)?|\d{1,2}\s*(?:am|pm))$", re.I
)
_CLOCK = re.compile(r"\b\d{1,2}:\d{2}\b")


def _rule_text(due: dict[str, Any]) -> str:
    """'every monday at 15:00' -> 'every monday': the time is shown apart. Only for English rules."""
    text = str(due.get("string") or "")
    return _TIME_AT_END.sub("", text) if (due.get("lang") or "en") == "en" else text


def _with_time(rule: str, at: time | None) -> str:
    """The repetition with its time of day, which Todoist needs in the text for the next ones."""
    return f"{_TIME_AT_END.sub('', rule)} at {at:%H:%M}" if at else rule


def _optional_id(value: object) -> str | None:
    return str(value) if value not in (None, "") else None


def parse_section(raw: dict[str, Any]) -> Section | None:
    if raw.get("is_deleted") or raw.get("is_archived"):
        return None
    return Section(id=str(raw["id"]), project_id=str(raw["project_id"]), name=str(raw.get("name", "")))


def parse_project(raw: dict[str, Any]) -> Project | None:
    if raw.get("is_deleted") or raw.get("is_archived"):
        return None
    color = raw.get("color")
    name = _COLOR_IDS.get(color, "") if isinstance(color, int) else str(color or "")
    return Project(
        id=str(raw["id"]),
        name=str(raw.get("name", "")),
        color=COLORS.get(name, DEFAULT_COLOR),
        is_inbox=bool(raw.get("inbox_project")),
    )


def task_body(new: NewTask) -> dict[str, Any]:
    body: dict[str, Any] = {"content": new.content, "priority": new.priority}
    if new.notes:
        body["description"] = new.notes
    if new.labels:
        body["labels"] = new.labels
    if new.parent_id:
        body["parent_id"] = new.parent_id  # a subtask is in its parent's project
    elif new.project_id:
        body["project_id"] = new.project_id
    if new.due:
        body["due"] = _due(new.due, new.due_time, new.repeat)
    return body


def _due(day: date, at: time | None, repeat: str | None) -> dict[str, Any]:
    """A `due` object to send. With both a date and a text, Todoist keeps the two as they are."""
    due: dict[str, Any] = {"date": day.isoformat() + (f"T{at:%H:%M}:00" if at else "")}
    if repeat:
        due |= {"string": _with_time(repeat, at), "lang": "en", "is_recurring": True}
    return due


def _fields(task: Task) -> dict[str, object]:
    """What the edit form can change, by the name the user knows it by (the project apart)."""
    return {
        "title": task.content.strip(),
        "notes": (task.description or "").strip(),
        "priority": task.priority,
        "date": task.due,
        "time": _clock(task),
        "repetition": (task.due_string or "").casefold() or None,
        "labels": set(task.labels),
        "duration": task.duration_minutes,
    }


def _clock(task: Task) -> time | None:
    return task.due_time.astimezone().time().replace(second=0, microsecond=0) if task.due_time else None


def _new_fields(new: NewTask, before: dict[str, object]) -> dict[str, object]:
    """The form's side. The time, repetition and labels stay as they were when the form leaves them out."""
    given = new.model_fields_set
    after: dict[str, object] = {
        "title": new.content.strip(),
        "notes": (new.notes or "").strip(),
        "priority": new.priority,
        "date": new.due,
        "time": new.due_time if "due_time" in given else before["time"],
        "repetition": ((new.repeat or "").strip().casefold() or None)
        if "repeat" in given
        else before["repetition"],
        "labels": set(new.labels or []) if new.labels is not None else before["labels"],
        "duration": new.duration_minutes if "duration_minutes" in given else before["duration"],
    }
    if after["time"] is None and before["time"] is not None:
        after["duration"] = None  # it means nothing without a time
    return after if new.due else {**after, "time": None, "repetition": None, "duration": None}


def _changed_due(due: dict[str, Any] | None, new: NewTask, touched: set[str]) -> dict[str, Any] | None:
    """The current `due` with the user's changes; what they did not change stays as it is in Todoist."""
    if new.due is None:
        return None
    if due is None:
        return _due(new.due, new.due_time, new.repeat)
    day, moment = parse_due(due)
    if "date" in touched:
        day = new.due
    if not touched & {"time", "repetition"}:
        return moved_due(due, day)
    at = moment.time().replace(second=0, microsecond=0) if moment else None
    if "time" in touched:
        at = new.due_time
    if "repetition" in touched:
        changed = _due(day, at, (new.repeat or "").strip() or None)
    else:
        changed = _due(day, at, None)
        if due.get("is_recurring"):
            changed |= {**_rule_at(due, at), "is_recurring": True}
    if at and str(due["date"]).endswith("Z") and due.get("timezone"):  # keep a fixed zone fixed
        changed |= {"date": _utc(datetime.combine(day, at).astimezone()), "timezone": due["timezone"]}
    return changed


def _rule_at(due: dict[str, Any], at: time | None) -> dict[str, str]:
    """The text of a repetition with another time of day."""
    text, lang = str(due.get("string") or ""), str(due.get("lang") or "en")
    if lang == "en":
        text = _TIME_AT_END.sub("", text)
        return {"string": _with_time(text, at), "lang": lang}
    if at is None:
        raise ServiceError(
            "This task's repetition is not written in English: remove its time in Todoist, "
            "or choose the repetition again here."
        )
    clock = f"{at:%H:%M}"
    return {"string": _CLOCK.sub(clock, text) if _CLOCK.search(text) else f"{text} {clock}", "lang": lang}


def _due_key(due: dict[str, Any] | None) -> tuple[object, ...] | None:
    """What identifies a due date, whatever way it is written."""
    if not due:
        return None
    day, moment = parse_due(due)
    recurring = bool(due.get("is_recurring"))
    return day, moment, recurring, str(due.get("string") or "").casefold() if recurring else None


def _plain_due(due: dict[str, Any] | None) -> dict[str, Any] | None:
    """A `due` as Todoist returned it, in the form it takes back."""
    return moved_due(due, parse_due(due)[0]) if due else None


@dataclass(frozen=True)
class SavedTask:
    """A finished change: the task as it is now and how to undo it."""

    task: Task | None
    undo: Steps = field(default_factory=list)


_CHANGED_SINCE = "This task changed again after that, so it cannot be undone."
_EDITABLE = ("content", "description", "priority", "labels", "due")


def _place(raw: dict[str, Any]) -> dict[str, str]:
    """Where a task is, as a move takes it: its parent, else its section, else its project."""
    for key in ("parent_id", "section_id", "project_id"):
        if raw.get(key):
            return {key: str(raw[key])}
    return {}


def _value(raw: dict[str, Any], key: str) -> Any:  # noqa: ANN401 (JSON)
    if key == "due":
        return _plain_due(raw.get("due"))
    if key == "labels":
        return _labels(raw)
    return raw.get(key) or (1 if key == "priority" else "")


def _comparable(value: Any, key: str) -> object:  # noqa: ANN401 (JSON)
    if key == "due":
        return _due_key(value)
    return sorted(value) if key == "labels" else value


def moved_due(due: dict[str, Any], day: date) -> dict[str, Any]:
    """Todoist's `due` object moved to `day`, keeping its time of day and its repetition."""
    raw = str(due["date"])
    _, moment = parse_due(due)
    if moment is None:
        when = day.isoformat()
    elif raw.endswith("Z"):  # fixed zone, given in UTC: same local time on the new day
        when = _utc(datetime.combine(day, moment.time()).astimezone())
    else:
        when = day.isoformat() + raw[DATE_LENGTH:]
    moved: dict[str, Any] = {"date": when, "timezone": due.get("timezone")}
    if due.get("is_recurring"):
        moved |= {"string": due.get("string"), "lang": due.get("lang") or "en", "is_recurring": True}
    return moved


class Durations(Protocol):
    """How long tasks take, for accounts where Todoist does not keep it (it is part of its paid plans)."""

    def get(self, task_id: str) -> int | None: ...
    def set(self, task_id: str, minutes: int | None) -> None: ...


class TodoistAuth(BrowserAuth):
    """Signing in with Windar's own registration. The other way is the user's API token."""

    company = "Todoist"
    product = "Todoist"
    authorize_url = "https://api.todoist.com/oauth/authorize"
    token_url = "https://api.todoist.com/oauth/access_token"  # noqa: S105 (endpoint URL)
    asked: ClassVar = {"scope": f"{_CHANGE},data:delete"}

    def _check_granted(self, answer: dict[str, Any]) -> None:
        """The page lets the user choose to allow reading only."""
        if _CHANGE not in re.split(r"[ ,]+", str(answer.get("scope", _CHANGE))):
            raise AuthRequired("Windar needs to change your tasks too. Sign in again and choose full access.")


class TodoistClient:
    """`token`: the user's API token, or what gives the one of the moment."""

    def __init__(
        self,
        token: str | Callable[[], str],
        http: httpx.Client | None = None,
        durations: Durations | None = None,
    ) -> None:
        self._durations = durations
        self._keeps_durations = True  # until it says no
        self._http = http or httpx.Client(timeout=TIMEOUT)
        self._token = token

    def _headers(self) -> dict[str, str]:
        token = self._token if isinstance(self._token, str) else self._token()
        return {"Authorization": f"Bearer {token}"}

    def close_connection(self) -> None:
        self._http.close()

    def _pages(self, path: str, params: dict[str, Any], key: str) -> Iterator[dict[str, Any]]:
        cursor: str | None = None
        while True:
            query = {**params, **({"cursor": cursor} if cursor else {})}
            body = json_body(
                send(self._http, "GET", f"{BASE_URL}{path}", params=query, headers=self._headers())
            )
            yield from cast("list[dict[str, Any]]", body.get(key, []))
            cursor = body.get("next_cursor")
            if not cursor:
                return

    def check_token(self) -> None:
        """Raises AuthRequired if the token is not accepted."""
        send(self._http, "GET", f"{BASE_URL}/tasks", params={"limit": 1}, headers=self._headers())

    def _parse(self, raw: dict[str, Any]) -> Task | None:
        task = parse_task(raw)
        if task is None or task.duration_minutes or task.due_time is None or self._durations is None:
            return task
        return task.model_copy(update={"duration_minutes": self._durations.get(task.id)})

    def active_tasks(self) -> list[Task]:
        return parse_each(self._pages("/tasks", {"limit": PAGE_SIZE}, "results"), self._parse, "Todoist task")

    def completed_tasks(self, since: datetime, until: datetime) -> list[Task]:
        """Completed tasks whose due date is in [since, until), queried in 6-week windows."""
        found: dict[str, Task] = {}
        start = since.astimezone(UTC)
        stop = until.astimezone(UTC)
        while start < stop:
            end = min(start + COMPLETED_WINDOW, stop)
            params = {"since": _utc(start), "until": _utc(end), "limit": PAGE_SIZE}
            items = self._pages("/tasks/completed/by_due_date", params, "items")
            for task in parse_each(items, self._parse, "completed Todoist task"):
                found[task.id] = task.model_copy(update={"completed": True})
            start = end
        return list(found.values())

    def projects(self) -> list[Project]:
        """Open projects, Inbox first, then in Todoist's order."""
        items = self._pages("/projects", {"limit": PAGE_SIZE}, "results")
        found = parse_each(items, parse_project, "Todoist project")
        return sorted(found, key=lambda p: not p.is_inbox)

    def sections(self) -> list[Section]:
        """Open sections of every project, in Todoist's order."""
        items = self._pages("/sections", {"limit": PAGE_SIZE}, "results")
        return parse_each(items, parse_section, "Todoist section")

    def labels(self) -> list[str]:
        """The names of the user's labels, in Todoist's order."""
        items = self._pages("/labels", {"limit": PAGE_SIZE}, "results")
        return parse_each(items, lambda raw: str(raw["name"]), "Todoist label")

    def history(self, now: datetime) -> list[Task]:
        """Tasks completed in the last years, latest first."""
        found: dict[str, Task] = {}
        end, empty = now.astimezone(UTC), 0
        for _ in range(HISTORY_WINDOWS):
            start = end - HISTORY_WINDOW
            params = {"since": _utc(start), "until": _utc(end), "limit": PAGE_SIZE}
            items = self._pages("/tasks/completed/by_completion_date", params, "items")
            tasks = parse_each(items, parse_task, "completed Todoist task")
            for task in tasks:
                found.setdefault(task.id, task.model_copy(update={"completed": True}))
            empty = 0 if tasks else empty + 1
            if empty >= HISTORY_GAP:
                break
            end = start
        return list(found.values())

    def _task_url(self, task_id: str, action: str = "") -> str:
        url = f"{BASE_URL}/tasks/{quote(task_id, safe='')}"
        return f"{url}/{action}" if action else url

    def _read(self, task_id: str) -> dict[str, Any]:
        return json_body(send(self._http, "GET", self._task_url(task_id), headers=self._headers()))

    def _post(self, url: str, body: dict[str, Any] | None = None) -> None:
        def post(body: dict[str, Any] | None) -> None:
            send(self._http, "POST", url, json=body, headers=self._headers())

        journal.write(body, post)

    def _get_task(self, task_id: str) -> dict[str, Any]:
        try:
            raw: dict[str, Any] = journal.read(lambda: self._read(task_id))
        except NotFound as exc:
            raise Conflict("This task was completed or deleted, so it cannot be changed.") from exc
        if raw.get("is_deleted"):
            raise Conflict("This task was deleted elsewhere, so it cannot be changed.")
        return raw

    # ---- one write at a time ----------------------------------------------------------------------

    def _commands(self, commands: list[dict[str, Any]]) -> dict[str, str]:
        """Run sync commands; a failure comes inside a 200 answer. A command sent again with the same
        uuid is not run twice. Returns the real ids of the temporary ones."""

        def run(commands: list[dict[str, Any]]) -> dict[str, Any]:
            url = f"{BASE_URL}/sync"
            return json_body(
                send(self._http, "POST", url, json={"commands": commands}, headers=self._headers())
            )

        body = journal.write(commands, run)
        status = body.get("sync_status")
        for command in commands:
            result = status.get(command["uuid"]) if isinstance(status, dict) else None
            if result != "ok":
                reason = result.get("error") if isinstance(result, dict) else "no confirmation"
                raise ServiceError(f"Todoist did not save the task: {reason}")
        mapping = body.get("temp_id_mapping")
        return {str(k): str(v) for k, v in mapping.items()} if isinstance(mapping, dict) else {}

    def _command(self, kind: str, args: dict[str, Any]) -> dict[str, str]:
        return self._commands([{"type": kind, "uuid": _new_uuid(), "args": args}])

    def _patch(self, raw: dict[str, Any], args: dict[str, Any]) -> tuple[dict[str, Any], Step]:
        """Change `raw` (the task as just read). Returns it as saved, and the step that sets it back."""
        task_id = str(raw["id"])
        body = {key: value for key, value in args.items() if key != "due"}
        due = args.get("due")
        plain = due and not due.get("is_recurring") and len(due["date"]) == DATE_LENGTH
        if due and not (plain and _is_plain(raw.get("due"))):
            # Only the sync endpoint takes a date together with its time and repetition.
            self._command("item_update", {"id": task_id, **args})
            saved = self._get_task(task_id)
        else:
            if "due" in args:
                body |= {"due_date": due["date"]} if due else {"due_string": "no date"}
            url = self._task_url(task_id)
            saved = journal.write(
                body,
                lambda body: json_body(send(self._http, "POST", url, json=body, headers=self._headers())),
            )
        before = {key: _value(raw, key) for key in args}
        after = {key: _value(saved, key) for key in args}
        return saved, Step("patch", task_id, body=before, expect=after)

    def _move(self, raw: dict[str, Any], destination: dict[str, str]) -> Step:
        task_id = str(raw["id"])
        self._post(self._task_url(task_id, "move"), destination)
        return Step("move", task_id, body=dict(_place(raw)))

    def _set_duration(self, task_id: str, minutes: int | None, before: int | None) -> Step:
        """In Todoist if the account can, else on this computer. Returns the step that sets it back."""
        kept = False
        if self._keeps_durations:
            length = {"amount": minutes, "unit": "minute"} if minutes else None
            try:
                self._command("item_update", {"id": task_id, "duration": length})
                kept = _minutes(self._get_task(task_id).get("duration")) == minutes
            except (ServiceUnavailable, AuthRequired, Conflict):
                raise
            except ServiceError:
                log.info("Todoist does not keep durations for this account")
            self._keeps_durations = kept
        if self._durations is not None:
            self._durations.set(task_id, None if kept else minutes)
        return Step("duration", task_id, body={"minutes": before})

    def run(self, steps: Steps) -> tuple[Steps, dict[str, str]]:
        """Take these steps. Returns the ones that take them back, and the new ids of the tasks that had
        to be made again."""
        undo: Steps = []
        new_ids: dict[str, str] = {}
        for step in steps:
            undo = [*self._run_one(step, new_ids), *undo]
        return undo, new_ids

    def _run_one(self, step: Step, new_ids: dict[str, str]) -> Steps:
        if step.action == "delete":
            return self.delete_task(step.item_id)
        if step.action == "complete":
            return self.set_completed(step.item_id, bool(step.body["completed"]))
        if step.action == "recreate":
            return self._recreate(step.body, new_ids)
        try:
            raw = self._get_task(step.item_id)
        except Conflict as exc:
            raise Conflict(_CHANGED_SINCE) from exc
        if step.action == "move":
            return [self._move(raw, step.body)]
        if step.action == "duration":
            task = self._parse(raw)
            before = task.duration_minutes if task else None
            return [self._set_duration(step.item_id, step.body["minutes"], before)]
        for key, value in (step.expect or {}).items():
            if _comparable(value, key) != _comparable(_value(raw, key), key):
                raise Conflict(_CHANGED_SINCE)
        _, undo = self._patch(raw, step.body)
        return [undo]

    # ---- the user's changes -----------------------------------------------------------------------

    def create_task(self, new: NewTask, key: str | None = None) -> SavedTask:
        """Add a task. `key`: the same for every try, so that a lost answer does not add it twice."""
        temp_id = key or uuid.uuid4().hex
        command = {"type": "item_add", "uuid": temp_id, "temp_id": temp_id, "args": task_body(new)}
        task_id = self._commands([command]).get(temp_id)
        if task_id is None:  # an earlier try got through: the next refresh lists the task
            return SavedTask(None)
        if new.duration_minutes:
            self._set_duration(task_id, new.duration_minutes, None)
        return SavedTask(self._parse(self._get_task(task_id)), [Step("delete", task_id)])

    def update_task(self, original: Task, new: NewTask) -> SavedTask:
        """Change what differs between `original` (the task as the user opened it) and `new`; the rest
        is not sent. A new date keeps the time and the repetition.
        Raises Conflict when a changed field also changed in Todoist meanwhile."""
        before = _fields(original)
        after = _new_fields(new, before)
        touched = {name for name in before if before[name] != after[name]}
        moving = new.project_id is not None and new.project_id != original.project_id

        raw = self._get_task(original.id)
        current = self._parse(raw)
        if current is None:
            raise Conflict("This task was deleted elsewhere, so it cannot be changed.")
        check_conflict(
            "task",
            touched | ({"project"} if moving else set()),
            {**before, "project": original.project_id},
            {**_fields(current), "project": current.project_id},
            {**after, "project": new.project_id},
        )

        undo: Steps = []
        if moving and current.project_id != new.project_id:
            undo = [self._move(raw, {"project_id": str(new.project_id)})]
        args: dict[str, Any] = {}
        if "title" in touched:
            args["content"] = new.content
        if "notes" in touched:
            args["description"] = new.notes or ""
        if "priority" in touched:
            args["priority"] = new.priority
        if "labels" in touched:
            args["labels"] = new.labels or []
        if touched & {"date", "time", "repetition"}:
            args["due"] = _changed_due(raw.get("due"), new, touched)
        if args:
            raw, back = self._patch(raw, args)
            undo = [back, *undo]
        elif undo:
            raw = self._get_task(original.id)
        if "duration" in touched:
            undo = [
                self._set_duration(
                    original.id, cast("int | None", after["duration"]), current.duration_minutes
                ),
                *undo,
            ]
            raw = self._get_task(original.id)
        return SavedTask(self._parse(raw), undo)

    def delete_task(self, task_id: str) -> Steps:
        """Delete a task with its subtasks. One that is already gone counts as deleted.
        Todoist cannot bring a task back, so undoing it adds the same task again."""
        try:
            tree = journal.read(lambda: self._tree(self._read(task_id)))
        except NotFound:
            return []

        def delete(_plan: str) -> None:
            with suppress(NotFound):
                send(self._http, "DELETE", self._task_url(task_id), headers=self._headers())

        journal.write(task_id, delete)
        return [] if tree["task"].get("is_deleted") else [Step("recreate", task_id, body=tree)]

    def _tree(self, raw: dict[str, Any]) -> dict[str, Any]:
        """A task with its open subtasks, and theirs."""
        children = self._pages("/tasks", {"parent_id": str(raw["id"]), "limit": PAGE_SIZE}, "results")
        return {"task": raw, "children": [self._tree(child) for child in list(children)]}

    def _recreate(self, tree: dict[str, Any], new_ids: dict[str, str]) -> Steps:
        commands: list[dict[str, Any]] = []

        def add(node: dict[str, Any], place: dict[str, str]) -> None:
            raw = node["task"]
            values = {key: _value(raw, key) for key in _EDITABLE}
            args = {key: value for key, value in values.items() if value} | place
            if raw.get("duration"):
                args["duration"] = raw["duration"]
            temp_id = _new_uuid()
            commands.append({"type": "item_add", "uuid": temp_id, "temp_id": temp_id, "args": args})
            old_ids[temp_id] = str(raw["id"])
            for child in node["children"]:
                add(child, {"parent_id": temp_id})

        old_ids: dict[str, str] = {}
        place = _place(tree["task"])
        if place.get("parent_id") in new_ids:
            place = {"parent_id": new_ids[place["parent_id"]]}
        add(tree, place)
        made = self._commands(commands)
        new_ids.update({old: made[temp] for temp, old in old_ids.items() if temp in made})
        for temp, old in old_ids.items():
            if self._durations and temp in made and (minutes := self._durations.get(old)):
                self._durations.set(made[temp], minutes)
        root = made.get(commands[0]["temp_id"])
        return [Step("delete", root)] if root else []

    def set_completed(self, task_id: str, completed: bool, due: date | None = None) -> Steps:
        """Complete or reopen a task. Completing a repeating one moves it to its next date.
        `due`: the date it was completed for; refused if it is past that already."""
        url = self._task_url(task_id, "close" if completed else "reopen")
        undo = [Step("complete", task_id, body={"completed": not completed})]
        if completed:
            raw = self._get_task(task_id)
            current = raw.get("due")
            if current and current.get("is_recurring"):
                if due and parse_due(current)[0] > due:
                    raise Conflict("This task already has a later date, so it was not completed.")
                undo = [Step("patch", task_id, body={"due": _plain_due(current)})]

                def close(_plan: object) -> None:
                    send(self._http, "POST", url, headers=self._headers())

                def settle(plan: object) -> None:
                    if _due_key(_plain_due(self._read(task_id).get("due"))) == _due_key(_plain_due(current)):
                        close(plan)  # still on its old date: the earlier try did not get through

                journal.write(None, close, settle)
                return undo
        self._post(url)
        return undo


def _new_uuid() -> str:
    """The same again when a change is tried again."""
    return str(journal.read(lambda: uuid.uuid4().hex))


def _is_plain(due: dict[str, Any] | None) -> bool:
    """A day alone, or no date: nothing that setting another day would lose."""
    return not due or (not due.get("is_recurring") and len(str(due["date"])) == DATE_LENGTH)


def _utc(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
