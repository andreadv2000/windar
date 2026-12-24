"""Repetition rules: between the form's Repeat and the RRULE text Google Calendar keeps."""

import re
from datetime import UTC, date, datetime, time, timedelta, tzinfo
from typing import cast, get_args

from dateutil.rrule import rrulestr

from ..models import Recurrence, Repeat, Weekday

WEEKDAYS: tuple[Weekday, ...] = get_args(Weekday)
_FREQUENCIES: tuple[str, ...] = get_args(Recurrence)
_SHOWN_PARTS = {"FREQ", "INTERVAL", "BYDAY", "BYMONTHDAY", "BYMONTH", "WKST", "UNTIL", "COUNT"}
_STAMP = re.compile(r"\d{8}(T\d{6}Z?)?")
_LAST_WEEK = 5


def weekday(day: date) -> Weekday:
    return WEEKDAYS[day.weekday()]


def _nth(day: date) -> str:
    """'2TU' for a second Tuesday; the fifth one counts as the last ('-1TU')."""
    n = (day.day - 1) // 7 + 1
    return f"{-1 if n == _LAST_WEEK else n}{weekday(day)}"


def rule_until(last: date, zone: tzinfo | None) -> str:
    """The end of the last day: in UTC for timed events (`zone`), a plain day for all-day ones."""
    if zone is None:
        return last.strftime("%Y%m%d")
    return datetime.combine(last, time(23, 59, 59), zone).astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")


def to_rule(repeat: Repeat, first: date, zone: tzinfo | None) -> str:
    """The RRULE of a series starting on `first`; `zone` for timed events, None for all-day ones."""
    parts = [f"FREQ={repeat.freq.upper()}"]
    if repeat.interval > 1:
        parts.append(f"INTERVAL={repeat.interval}")
    if repeat.freq == "weekly" and repeat.days:
        parts.append("BYDAY=" + ",".join(d for d in WEEKDAYS if d in repeat.days))
    if repeat.freq == "monthly" and repeat.on_weekday:
        parts.append(f"BYDAY={_nth(first)}")
    if repeat.until:
        parts.append(f"UNTIL={rule_until(repeat.until, zone)}")
    if repeat.count:
        parts.append(f"COUNT={repeat.count}")
    return "RRULE:" + ";".join(parts)


def rule_parts(rule: str) -> dict[str, str]:
    pairs = (p.partition("=") for p in rule.removeprefix("RRULE:").split(";") if p)
    return {key.upper(): value for key, _, value in pairs}


def last_day(value: str, zone: tzinfo | None, at: time) -> date:
    """The last day an occurrence starting `at` this time of day can be on."""
    if "T" not in value:
        return datetime.strptime(value, "%Y%m%d").date()  # noqa: DTZ007 (a plain day)
    moment = datetime.strptime(value.rstrip("Z"), "%Y%m%dT%H%M%S")  # noqa: DTZ007 (zone set below)
    if value.endswith("Z"):
        moment = moment.replace(tzinfo=UTC).astimezone(zone).replace(tzinfo=None)
    return moment.date() - timedelta(days=moment.time() < at)


def from_rule(rule: str, first: date, zone: tzinfo | None, at: time = time()) -> Repeat | None:
    """The form's view of an RRULE, or None when it says something the form cannot show."""
    parts = rule_parts(rule)
    freq = parts.get("FREQ", "").lower()
    if freq not in _FREQUENCIES or not parts.keys() <= _SHOWN_PARTS:
        return None
    by_day = [d for d in parts.get("BYDAY", "").split(",") if d]
    days: list[Weekday] = []
    on_weekday = False
    if freq == "weekly" and all(d in WEEKDAYS for d in by_day):
        days = [d for d in WEEKDAYS if d in by_day]
    elif freq == "monthly" and by_day == [_nth(first)]:
        on_weekday = True
    elif by_day:
        return None
    if parts.get("BYMONTHDAY", str(first.day)) != str(first.day):
        return None
    if parts.get("BYMONTH", str(first.month)) != str(first.month) or (
        "BYMONTH" in parts and freq != "yearly"
    ):
        return None
    try:
        return Repeat(
            freq=cast("Recurrence", freq),
            interval=int(parts.get("INTERVAL", 1)),
            days=days,
            on_weekday=on_weekday,
            until=last_day(parts["UNTIL"], zone, at) if "UNTIL" in parts else None,
            count=int(parts["COUNT"]) if "COUNT" in parts else None,
        )
    except ValueError:
        return None


def moved(repeat: Repeat, old: date, new: date) -> Repeat:
    """The repetition after an occurrence on `old` moved to `new`: its weekday goes along."""
    days = repeat.days
    if weekday(old) in days:
        kept = {d for d in days if d != weekday(old)} | {weekday(new)}
        days = [d for d in WEEKDAYS if d in kept]
    until = repeat.until + max(new - old, timedelta(0)) if repeat.until else None
    return repeat.model_copy(update={"days": days, "until": until})


def first_day(repeat: Repeat, day: date) -> date:
    """The first day from `day` on that the repetition falls on: its series must start there."""
    if repeat.freq == "weekly" and repeat.days:
        while weekday(day) not in repeat.days:
            day += timedelta(days=1)
    return day


def rule_of(lines: list[str]) -> str | None:
    return next((line for line in lines if line.startswith("RRULE:")), None)


def with_rule(lines: list[str], rule: str) -> list[str]:
    """The recurrence lines with another RRULE; skipped and added days stay."""
    return [rule if line.startswith("RRULE:") else line for line in lines]


def ended_before(rule: str, split: date, zone: tzinfo | None) -> str:
    """The rule made to stop the day before `split`, a day in the series' `zone` (None: all-day)."""
    until = rule_until(split - timedelta(days=1), zone)
    kept = [p for p in rule.split(";") if not p.upper().startswith(("UNTIL=", "COUNT="))]
    return ";".join([*kept, f"UNTIL={until}"])


def count_before(rule: str, first: datetime, split: datetime) -> int:
    """How many occurrences come before `split`. Both are wall-clock times in the series' zone."""
    dates = rrulestr(re.sub(r";UNTIL=[^;]*", "", rule), dtstart=first)
    found = 0
    for occurrence in dates:
        if occurrence >= split:
            break
        found += 1
    return found


def with_count(rule: str, count: int) -> str:
    return re.sub(r"COUNT=\d+", f"COUNT={count}", rule)


def after_move(repeat: Repeat | None, first: date, old: date, new: date) -> date | None:
    """The first day, from `first` on, of a series on several weekdays of which the one of `old` moved
    to `new` while the others stay. None: all of the series moves alike."""
    by = new - old
    if not (repeat and repeat.freq == "weekly" and len(repeat.days) > 1 and by.days % 7):
        return None
    if weekday(old) not in repeat.days:
        return None
    others = repeat.model_copy(update={"days": [d for d in repeat.days if d != weekday(old)]})
    only = repeat.model_copy(update={"days": [weekday(old)]})
    return min(first_day(others, first), first_day(only, first) + by)


def shifted(line: str, delta: timedelta, days: timedelta = timedelta(0), only: Weekday | None = None) -> str:
    """An EXDATE or RDATE line for a series whose times moved by `delta`, and by `days` too: all of them,
    or those on the weekday `only`."""

    def move(match: re.Match[str]) -> str:
        text = match[0]
        form = "%Y%m%dT%H%M%S" if "T" in text else "%Y%m%d"
        at = datetime.strptime(text.rstrip("Z"), form)  # noqa: DTZ007 (same zone out as in)
        at += delta + (days if only in (None, weekday(at)) else timedelta(0))
        return at.strftime(form) + ("Z" if text.endswith("Z") else "")

    head, colon, values = line.partition(":")
    return head + colon + _STAMP.sub(move, values)
