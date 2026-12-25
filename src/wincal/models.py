"""Data shared by the services, the cache and the UI. Field names are camelCase on the wire."""

from collections.abc import Callable
from datetime import date, datetime, time
from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    ValidationInfo,
    field_validator,
    model_validator,
)
from pydantic.alias_generators import to_camel

DATE_LENGTH = len("YYYY-MM-DD")


def _parse_when(value: object) -> object:
    """'YYYY-MM-DD' -> date, longer ISO strings -> datetime. Keeps date vs datetime unambiguous."""
    if isinstance(value, str):
        return date.fromisoformat(value) if len(value) == DATE_LENGTH else datetime.fromisoformat(value)
    return value


When = Annotated[datetime | date, BeforeValidator(_parse_when)]
"""A day (all-day items) or an aware instant (timed items)."""

ResponseStatus = Literal["accepted", "tentative", "needsAction", "declined"]
ServiceState = Literal["ok", "needs_auth", "needs_setup", "error", "disabled"]
Recurrence = Literal["daily", "weekly", "monthly", "yearly"]
Priority = Literal[1, 2, 3, 4]
Weekday = Literal["MO", "TU", "WE", "TH", "FR", "SA", "SU"]
Scope = Literal["one", "following", "all"]
"""Which occurrences of a repeating event a change is for."""
Answer = Literal["accepted", "tentative", "declined"]


def _check_span(start: date, end: date, all_day: bool, *, allow_empty: bool) -> None:
    """All-day: two dates. Timed: two timezone-aware datetimes. End after start."""
    if all_day:
        if isinstance(start, datetime) or isinstance(end, datetime):
            raise ValueError("all-day events use dates")
    elif not (isinstance(start, datetime) and isinstance(end, datetime)):
        raise ValueError("timed events use datetimes")
    elif start.tzinfo is None or end.tzinfo is None:
        raise ValueError("timed events need timezone-aware datetimes")
    if end < start or (end == start and not allow_empty):
        raise ValueError("end must be after start")


class WireModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, frozen=True)


EMAIL = r"^[^@\s<>,;]+@[^@\s<>,;]+\.[^@\s<>,;]+$"
MAX_ALERT_MINUTES = 40320  # four weeks: Google's limit for reminders
MAX_TASK_MINUTES = 24 * 60


class Repeat(WireModel):
    """How an event repeats, as far as the form can show it."""

    freq: Recurrence
    interval: int = Field(default=1, ge=1, le=99)
    """Every `interval` days, weeks..."""
    days: list[Weekday] = Field(default_factory=list)
    """Weekly: on these days; empty = the day the event starts on."""
    on_weekday: bool = False
    """Monthly: on the same weekday (e.g. the second Tuesday) instead of the same date."""
    until: date | None = None
    """Last day, inclusive."""
    count: int | None = Field(default=None, ge=1, le=999)

    @model_validator(mode="after")
    def _one_end(self) -> "Repeat":
        if self.until and self.count:
            raise ValueError("give either the last day or how many times")
        return self


def _parse_repeat(value: object) -> object:
    """'weekly' alone means every week."""
    return {"freq": value} if isinstance(value, str) else value


class SeriesInfo(WireModel):
    """The repetition of the series an event belongs to."""

    repeat: Repeat | None = None
    custom: bool = False
    """It repeats in a way the form cannot show (then `repeat` is None)."""


class Calendar(WireModel):
    id: str
    name: str
    color: str
    can_write: bool
    default_reminders: list[int] = Field(default_factory=list)
    """Minutes before an event at which Google Calendar notifies, for events that keep the default."""


class Attendee(WireModel):
    """A guest of a Google event."""

    name: str
    response_status: ResponseStatus = "needsAction"
    organizer: bool = False
    email: str | None = None
    me: bool = False


class Event(WireModel):
    id: str
    """Unique across calendars: '<calendarId>:<googleEventId>'."""
    calendar_id: str
    title: str
    location: str | None = None
    start: When
    """date for all-day events, aware datetime otherwise."""
    end: When
    """Exclusive."""
    all_day: bool
    response_status: ResponseStatus = "accepted"
    reminders: list[int] = Field(default_factory=list)
    """Minutes before the start at which to notify (all-day events: before midnight of the first day)."""
    calendar_name: str | None = None
    link: str | None = None
    """The event in Google Calendar's web app, or on GitHub."""
    description: str | None = None
    recurring: bool = False
    """One occurrence of a repeating series."""
    own_reminders: bool = False
    """The reminders are the event's own, not its calendar's default ones."""
    attendees: list[Attendee] = Field(default_factory=list)
    attachments: list[str] = Field(default_factory=list)
    """Titles of the attached files."""
    series_id: str | None = None
    """The repeating event this is an occurrence of."""
    can_modify: bool = True
    """False for an invitation: only its organizer can move or rename it."""
    meet: bool = False
    """It has a Google Meet (or other) conference attached."""
    meeting_link: str | None = None
    """Where to join: the conference, or a meeting link found in the place or the notes."""
    pending: bool = False
    """Changed here while offline: not sent yet."""
    color_id: str | None = None
    """Its own color, one of Google Calendar's ("1" to "11"). None: its calendar's."""

    @model_validator(mode="after")
    def _check_kind(self) -> "Event":
        _check_span(self.start, self.end, self.all_day, allow_empty=True)
        return self


class Task(WireModel):
    id: str
    content: str
    due: date | None = None
    """None: a task without a date, listed apart from the calendar."""
    due_time: datetime | None = None
    completed: bool
    priority: Priority = 1
    """Todoist: 1 = normal, 4 = urgent."""
    project_id: str | None = None
    section_id: str | None = None
    description: str | None = None
    labels: list[str] = Field(default_factory=list)
    parent_id: str | None = None
    """The task this is a subtask of."""
    recurring: bool = False
    due_string: str | None = None
    """How it repeats, in Todoist's words ("every monday"), in the language it was written in."""
    duration_minutes: int | None = None
    """How long it takes, if known."""
    link: str | None = None
    """Its page on the web, for a pull request of GitHub."""
    can_modify: bool = True
    """False for what Windar only reads, from GitHub."""
    pending: bool = False
    """Changed here while offline: not sent yet."""


class Section(WireModel):
    """A Todoist section: a group of tasks inside a project."""

    id: str
    project_id: str
    name: str


class ShowOption(WireModel):
    """Something the widget can show or hide: a calendar, a Todoist project or one of its sections,
    a GitHub repository or what to show of them."""

    key: str
    name: str
    color: str | None = None
    shown: bool
    children: list["ShowOption"] = Field(default_factory=list)
    account: str | None = None
    """Calendars: the id of the account they are in."""


class NewEvent(WireModel):
    calendar_id: str = Field(min_length=1)
    title: str = Field(min_length=1, max_length=1024)
    location: str | None = Field(default=None, max_length=1024)
    time_zone: str | None = None
    """IANA zone (e.g. 'Europe/Vienna'). Timed events may then give start/end as wall-clock times."""
    start: When
    end: When
    all_day: bool
    recurrence: Annotated[Repeat | None, BeforeValidator(_parse_repeat)] = None
    """When changing a series: left out = as it was, None = no longer repeating."""
    rules: list[Annotated[str, Field(pattern=r"^(RRULE|EXDATE|RDATE)[:;]", max_length=8192)]] = Field(
        default_factory=list, max_length=10
    )
    """From an .ics file: how it repeats, as iCal lines, in place of `recurrence`."""
    guests: list[Annotated[str, Field(pattern=EMAIL, max_length=254)]] | None = Field(
        default=None, max_length=200
    )
    """Email addresses, without the user's own. None = as they are."""
    meet: bool | None = None
    """Give it a Google Meet link, or take it away. None = as it is."""
    notify_guests: bool = True
    """Google emails the guests about this."""
    notes: str | None = Field(default=None, max_length=8192)
    attachment_ids: list[str] = Field(default_factory=list, max_length=10)
    """Files picked in this session (Api.pick_attachments), uploaded to Google Drive on creation."""
    alert: Annotated[int, Field(ge=0, le=MAX_ALERT_MINUTES)] | Literal["default", "none"] = "default"
    """Notify this many minutes before the start; "default" = the calendar's own reminders."""
    color_id: Annotated[str, Field(pattern=r"^([1-9]|1[01])?$")] | None = None
    """One of Google Calendar's colors, "" for the calendar's own. None = as it is."""

    @field_validator("time_zone")
    @classmethod
    def _known_zone(cls, value: str | None) -> str | None:
        if value is not None:
            try:
                ZoneInfo(value)
            except (ZoneInfoNotFoundError, ValueError) as exc:
                raise ValueError(f"unknown time zone {value!r}") from exc
        return value

    @field_validator("start", "end")
    @classmethod
    def _in_zone(cls, value: date | datetime, info: ValidationInfo) -> date | datetime:
        """Wall-clock times are read in the event's time zone."""
        zone = info.data.get("time_zone")
        if isinstance(value, datetime) and value.tzinfo is None and zone:
            return value.replace(tzinfo=ZoneInfo(zone))
        return value

    @model_validator(mode="after")
    def _check(self) -> "NewEvent":
        _check_span(self.start, self.end, self.all_day, allow_empty=False)
        if self.recurrence and not self.all_day and not self.time_zone:
            raise ValueError("repeating timed events need a time zone")
        return self


def _or_none(parse: Callable[[str], object], length: int) -> Callable[[object], object]:
    """A validator that turns text `parse` cannot read, or of another length, into None."""

    def check(value: object) -> object:
        if not isinstance(value, str) or len(value) != length:
            return None
        try:
            parse(value)
        except ValueError:
            return None
        return value

    return check


DayText = Annotated[str | None, BeforeValidator(_or_none(date.fromisoformat, DATE_LENGTH))]
"""YYYY-MM-DD."""
TimeText = Annotated[str | None, BeforeValidator(_or_none(time.fromisoformat, len("HH:MM")))]
"""HH:MM, 24 hours."""


class PhotoReading(WireModel):
    """What was read in a photo, to fill in the new item form. None = not in the photo."""

    kind: Literal["event", "task"]
    title: str = Field(min_length=1)
    location: str | None = None
    all_day: bool = False
    start_date: DayText = None
    """For a task, its due day."""
    start_time: TimeText = None
    end_date: DayText = None
    """Inclusive."""
    end_time: TimeText = None
    recurrence: Recurrence | None = None
    notes: str | None = None
    more_items: bool = False
    """The photo shows other events or tasks too."""


def _clock_time(value: object) -> object:
    return time.fromisoformat(value) if isinstance(value, str) else value


class NewTask(WireModel):
    content: str = Field(min_length=1, max_length=500)
    due: date | None = None
    priority: Priority = 1
    """Todoist: 1 = none, 4 = urgent."""
    project_id: str | None = None
    """None = Inbox."""
    notes: str | None = Field(default=None, max_length=8192)
    # When changing a task, the fields below stay as they are if left out.
    due_time: Annotated[time | None, BeforeValidator(_clock_time)] = None
    """HH:MM, local time."""
    repeat: str | None = Field(default=None, max_length=200)
    """In Todoist's words: "every day", "every 2 weeks"... None = does not repeat."""
    labels: list[Annotated[str, Field(min_length=1, max_length=128)]] | None = Field(
        default=None, max_length=50
    )
    duration_minutes: int | None = Field(default=None, ge=1, le=MAX_TASK_MINUTES)
    """How long it takes. None = not said."""
    parent_id: str | None = None

    @model_validator(mode="after")
    def _time_needs_a_day(self) -> "NewTask":
        if self.due is None and (self.due_time or self.repeat):
            raise ValueError("a time or a repetition needs a date")
        return self


class Project(WireModel):
    """A Todoist project."""

    id: str
    name: str
    color: str
    is_inbox: bool = False


class Place(WireModel):
    """A location search result."""

    name: str
    address: str


class EventTemplate(WireModel):
    """A new event filled in beforehand, all but its day."""

    id: str = Field(default="", max_length=64)
    name: str = Field(min_length=1, max_length=100)
    title: str = Field(default="", max_length=1024)
    location: str = Field(default="", max_length=1024)
    all_day: bool = False
    start_time: TimeText = None
    """None = the time the form has."""
    minutes: int = Field(default=60, ge=0, le=31 * 24 * 60)
    """How long it lasts."""
    calendar_id: str = Field(default="", max_length=1024)
    recurrence: Repeat | None = None
    guests: list[Annotated[str, Field(pattern=EMAIL, max_length=254)]] = Field(
        default_factory=list, max_length=200
    )
    meet: bool = False
    alert: Annotated[int, Field(ge=0, le=MAX_ALERT_MINUTES)] | Literal["default", "none"] = "default"
    color_id: Annotated[str, Field(pattern=r"^([1-9]|1[01])?$")] = ""
    notes: str = Field(default="", max_length=8192)


class PickedFile(WireModel):
    """A file chosen as an event attachment; the UI knows it only by id."""

    id: str
    name: str
    size: int


class AccountStatus(WireModel):
    """A connected calendar account, for the page that manages them."""

    id: str
    service: Literal["google", "microsoft", "icloud"]
    name: str
    """Its address."""
    connected: bool
    """False: it needs a new sign-in."""


class SourceStatus(WireModel):
    google: ServiceState = "ok"
    todoist: ServiceState = "ok"
    offline: bool = False
    updated_at: datetime | None = None
    message: str | None = None
    pending: int = 0
    """Changes made offline, waiting to be sent."""
    problems: list[str] = Field(default_factory=list)
    """Changes made offline that could not be saved in the end."""
    undo: str | None = None
    """What Ctrl+Z would take back, e.g. 'Move "Gym"'."""
    redo: str | None = None


class SearchResult(WireModel):
    """Found in the services themselves, beyond the days that are loaded."""

    events: list["Event"] = Field(default_factory=list)
    tasks: list["Task"] = Field(default_factory=list)
    unavailable: list[str] = Field(default_factory=list)
    """What could not be searched."""


class Snapshot(WireModel):
    calendars: list[Calendar] = Field(default_factory=list)
    events: list[Event] = Field(default_factory=list)
    tasks: list[Task] = Field(default_factory=list)
    """Tasks with a due date."""
    undated: list[Task] = Field(default_factory=list)
    """Open tasks without one."""
    status: SourceStatus = Field(default_factory=SourceStatus)
