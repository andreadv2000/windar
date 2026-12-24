from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest

from wincal.models import Repeat
from wincal.services import recurrence as r

VIENNA = ZoneInfo("Europe/Vienna")
TUESDAY = date(2026, 12, 8)  # the second Tuesday of the month


@pytest.mark.parametrize(
    ("repeat", "rule"),
    [
        (Repeat(freq="daily"), "FREQ=DAILY"),
        (Repeat(freq="daily", interval=3, count=5), "FREQ=DAILY;INTERVAL=3;COUNT=5"),
        (Repeat(freq="weekly", days=["MO", "WE"]), "FREQ=WEEKLY;BYDAY=MO,WE"),
        (Repeat(freq="monthly", on_weekday=True), "FREQ=MONTHLY;BYDAY=2TU"),
        (Repeat(freq="yearly", until=date(2030, 12, 8)), "FREQ=YEARLY;UNTIL=20301208T225959Z"),
    ],
)
def test_rules_read_back_as_written(repeat: Repeat, rule: str) -> None:
    assert r.to_rule(repeat, TUESDAY, VIENNA) == f"RRULE:{rule}"
    assert r.from_rule(f"RRULE:{rule}", TUESDAY, VIENNA) == repeat


def test_all_day_series_end_on_a_plain_day() -> None:
    rule = r.to_rule(Repeat(freq="daily", until=date(2027, 1, 5)), TUESDAY, None)
    assert rule == "RRULE:FREQ=DAILY;UNTIL=20270105"
    assert r.from_rule(rule, TUESDAY, None) == Repeat(freq="daily", until=date(2027, 1, 5))


@pytest.mark.parametrize(
    "rule",
    [
        "FREQ=HOURLY",
        "FREQ=MONTHLY;BYDAY=1MO,3MO",
        "FREQ=MONTHLY;BYDAY=TU;BYSETPOS=2",
        "FREQ=MONTHLY;BYMONTHDAY=15",
        "FREQ=YEARLY;BYMONTH=3",
        "FREQ=DAILY;BYDAY=MO,TU",
    ],
)
def test_rules_the_form_cannot_show(rule: str) -> None:
    assert r.from_rule(f"RRULE:{rule}", TUESDAY, VIENNA) is None


def test_ending_and_counting_a_series() -> None:
    split = date(2026, 12, 22)
    ended = r.ended_before("RRULE:FREQ=WEEKLY;COUNT=9", split, VIENNA)
    assert ended == "RRULE:FREQ=WEEKLY;UNTIL=20261221T225959Z"
    assert r.ended_before("RRULE:FREQ=DAILY;UNTIL=20300101", split, None).endswith("UNTIL=20261221")
    # Ended by another app a second before an occurrence at 10:00: the day before is the last one.
    last = r.from_rule("RRULE:FREQ=DAILY;UNTIL=20261222T085959Z", TUESDAY, VIENNA, time(10))
    assert last
    assert last.until == date(2026, 12, 21)
    first = datetime(2026, 12, 8, 10)
    assert r.count_before("RRULE:FREQ=WEEKLY;COUNT=9", first, datetime(2026, 12, 22, 10)) == 2


def test_moving_a_series_takes_its_weekday_along() -> None:
    repeat = Repeat(freq="weekly", days=["MO", "WE"])
    assert r.moved(repeat, date(2026, 12, 9), date(2026, 12, 11)).days == ["MO", "FR"]
    assert r.first_day(repeat, date(2026, 12, 10)) == date(2026, 12, 14)


def test_shifted_exceptions() -> None:
    line = "EXDATE;TZID=Europe/Vienna:20261215T090000,20261222T090000"
    assert r.shifted(line, timedelta(hours=1)).endswith(":20261215T100000,20261222T100000")
