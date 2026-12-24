import subprocess
import sys
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from wincal.config import AppConfig, load_config
from wincal.desktop.toasts import build_toast
from wincal.models import Event, Snapshot, SourceStatus, Task
from wincal.notifications import (
    KEEP_SENT,
    Notice,
    NotificationService,
    SentLog,
    due_now,
    lead_time,
    notices,
)

START = datetime(2026, 12, 15, 9, tzinfo=UTC).astimezone()


def report(project_id: str | None = "p") -> Task:
    return Task(
        id="t1",
        content="Send report",
        due=START.date(),
        due_time=START,
        completed=False,
        project_id=project_id,
    )


def snapshot(events: list[Event] = (), tasks: list[Task] = ()) -> Snapshot:  # type: ignore[assignment]
    status = SourceStatus(google="ok", todoist="ok", offline=False)
    return Snapshot(calendars=[], events=list(events), tasks=list(tasks), status=status)


def gym(**over: object) -> Event:
    fields: dict[str, object] = {
        "id": "c:gym",
        "calendar_id": "c",
        "title": "Gym",
        "start": START,
        "end": START + timedelta(hours=1),
        "all_day": False,
        "reminders": [10],
        "calendar_name": "Sport",
        "location": "Sports center",
    }
    return Event.model_validate({**fields, **over})


def test_an_event_gives_a_reminder_and_a_start_notice() -> None:
    found = {n.kind: n for n in notices(snapshot([gym()]))}
    assert found["reminder"].at == START - timedelta(minutes=10)
    assert found["reminder"].minutes_before == 10
    assert found["start"].at == START
    assert found["start"].day == START.date()


def test_all_day_events_get_reminders_but_no_start_notice() -> None:
    event = gym(start=date(2026, 12, 15), end=date(2026, 12, 16), all_day=True, reminders=[60])
    assert [n.kind for n in notices(snapshot([event]))] == ["reminder"]


def test_only_open_tasks_with_a_time() -> None:
    timed = Task(
        id="t1", content="Send report", due=START.date(), due_time=START, completed=False, project_id="p"
    )
    done = timed.model_copy(update={"id": "t2", "completed": True})
    untimed = Task(id="t3", content="Read", due=START.date(), completed=False)
    found = notices(snapshot(tasks=[timed, done, untimed]), {"p": "Inbox"})
    assert [(n.kind, n.task_id, n.detail) for n in found] == [("task", "t1", "Inbox")]


def test_due_now_skips_sent_future_and_stale() -> None:
    found = notices(snapshot([gym()]))
    at_reminder = START - timedelta(minutes=10)
    assert [n.kind for n in due_now(found, at_reminder, set())] == ["reminder"]
    assert due_now(found, at_reminder - timedelta(seconds=1), set()) == []
    sent = {n.key for n in found if n.kind == "reminder"}
    assert due_now(found, at_reminder + timedelta(seconds=30), sent) == []


def test_an_event_missed_while_asleep_is_announced_as_long_as_it_runs() -> None:
    found = notices(snapshot([gym()]))
    # Only the start notice: the late reminder would say "In 10 minutes".
    assert [n.kind for n in due_now(found, START + timedelta(minutes=40), set())] == ["start"]
    assert due_now(found, START + timedelta(hours=1), set()) == []  # over
    sent = {n.key for n in found}
    assert due_now(found, START + timedelta(minutes=40), sent) == []


def test_a_very_short_event_keeps_the_usual_margin() -> None:
    found = notices(snapshot([gym(end=START, reminders=[])]))
    assert [n.kind for n in due_now(found, START + timedelta(minutes=4), set())] == ["start"]
    assert due_now(found, START + timedelta(minutes=6), set()) == []


def test_a_days_long_event_is_not_announced_again_once_the_record_is_dropped() -> None:
    found = notices(snapshot([gym(end=START + timedelta(days=10), reminders=[])]))
    assert [n.kind for n in due_now(found, START + timedelta(days=2), set())] == ["start"]
    assert due_now(found, START + KEEP_SENT, set()) == []


def test_a_late_task_is_skipped() -> None:
    found = notices(snapshot(tasks=[report()]))
    assert due_now(found, START + timedelta(minutes=6), set()) == []


@pytest.mark.parametrize(
    ("over", "default", "expected"),
    [
        ({"reminders": []}, 10, [10]),
        ({"reminders": [30]}, 10, [30]),  # the calendar's or the event's own reminders win
        ({"reminders": [], "own_reminders": True}, 10, []),  # "no alert" chosen for this event
        ({"reminders": []}, 0, []),  # turned off
        ({"reminders": [], "all_day": True, "start": date(2026, 12, 15), "end": date(2026, 12, 16)}, 10, []),
    ],
)
def test_default_alert(over: dict[str, object], default: int, expected: list[int]) -> None:
    found = notices(snapshot([gym(**over)]), default_alert=default)
    assert [n.minutes_before for n in found if n.kind == "reminder"] == expected


def test_service_uses_the_default_alert(tmp_path: Path) -> None:
    service = NotificationService(
        snapshot=lambda: snapshot([gym(reminders=[])]),
        projects=dict,
        show=lambda n: None,
        sent=SentLog(tmp_path / "sent.json"),
        clock=lambda: START - timedelta(minutes=10),
        default_alert=10,
    )
    assert [n.kind for n in service.check()] == ["reminder"]


def test_default_alert_setting(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    assert load_config(path).default_alert_minutes == 10  # the file written on first run
    path.write_text("default_alert_minutes = 0", encoding="utf-8")
    assert load_config(path).default_alert_minutes == 0
    assert AppConfig().default_alert_minutes == 10  # config files from before the setting


def test_service_sends_each_notice_once_even_after_a_restart(tmp_path: Path) -> None:
    shown: list[str] = []
    now = START
    data = snapshot([gym(reminders=[])])

    def service() -> NotificationService:
        return NotificationService(
            snapshot=lambda: data,
            projects=dict,
            show=lambda n: shown.append(n.kind),
            sent=SentLog(tmp_path / "sent.json"),
            clock=lambda: now,
        )

    service().check()
    service().check()  # a new process reads what was sent
    assert shown == ["start"]


def test_task_notice_gets_the_project_name(tmp_path: Path) -> None:
    task = Task(
        id="t1", content="Send report", due=START.date(), due_time=START, completed=False, project_id="p"
    )
    service = NotificationService(
        snapshot=lambda: snapshot(tasks=[task]),
        projects=lambda: {"p": "Inbox"},
        show=lambda n: None,
        sent=SentLog(tmp_path / "sent.json"),
        clock=lambda: START,
    )
    assert [n.detail for n in service.check()] == ["Inbox"]


def test_lead_time_words() -> None:
    assert lead_time(10) == "In 10 minutes"
    assert lead_time(1) == "In 1 minute"
    assert lead_time(60) == "In 1 hour"
    assert lead_time(2880) == "In 2 days"


def test_toasts_carry_the_right_buttons() -> None:
    by_kind = {n.kind: n for n in notices(snapshot([gym()]))}
    reminder = build_toast(by_kind["reminder"])
    assert reminder.text_fields[:2] == ["Gym", f"In 10 minutes · {by_kind['reminder'].when}"]
    assert [a.content for a in reminder.actions] == ["Snooze", "Dismiss"]
    start = build_toast(by_kind["start"])
    assert start.actions[0].arguments == f"open:{START.date()}"  # type: ignore[union-attr]
    task = Task(id="t1", content="Send report", due=START.date(), due_time=START, completed=False)
    toast = build_toast(notices(snapshot(tasks=[task]))[0])
    assert [a.content for a in toast.actions] == ["Complete", "Snooze"]
    assert toast.actions[0].arguments == "complete:t1"  # type: ignore[union-attr]


def test_settings_change_the_alert_and_the_clock(tmp_path: Path) -> None:
    shown: list[Notice] = []
    service = NotificationService(
        snapshot=lambda: snapshot([gym(reminders=[])]),
        projects=dict,
        show=shown.append,
        sent=SentLog(tmp_path / "sent.json"),
        clock=lambda: START - timedelta(minutes=30),
        default_alert=10,
    )
    assert service.check() == []
    service.configure(default_alert=30, hour24=True)
    assert [n.minutes_before for n in service.check()] == [30]
    assert "M" not in shown[0].when  # no AM or PM


def failing_service(
    path: Path, clock: Callable[[], datetime], failures: int, tried: list[str]
) -> NotificationService:
    """Its first `failures` toasts are refused by Windows."""

    def show(notice: Notice) -> None:
        tried.append(notice.kind)
        if len(tried) <= failures:
            raise OSError("Windows refused")

    return NotificationService(
        snapshot=lambda: snapshot([gym(reminders=[])]),
        projects=dict,
        show=show,
        sent=SentLog(path),
        clock=clock,
    )


def test_a_failed_notification_is_tried_again_then_not_repeated(tmp_path: Path) -> None:
    tried: list[str] = []
    service = failing_service(tmp_path / "sent.json", lambda: START, 1, tried)
    for _ in range(4):
        service.check()
    assert tried == ["start", "start"]


def test_a_notification_that_keeps_failing_is_given_up(tmp_path: Path) -> None:
    tried: list[str] = []
    service = failing_service(tmp_path / "sent.json", lambda: START, 99, tried)
    for _ in range(6):
        service.check()
    assert len(tried) == NotificationService.MAX_TRIES


def test_a_failed_notification_is_not_tried_again_once_too_late(tmp_path: Path) -> None:
    tried: list[str] = []
    now = [START]
    service = failing_service(tmp_path / "sent.json", lambda: now[0], 99, tried)
    service.check()
    now[0] = START + timedelta(hours=1)  # the event is over
    service.check()
    assert tried == ["start"]


SHOW_FROM_ANOTHER_THREAD = """
import threading
from datetime import datetime
from pathlib import Path

import pythoncom  # as in the app: importing it makes this thread a single-threaded apartment

from wincal.desktop import toasts
from wincal.notifications import Notice

# An unregistered id: Windows accepts the toast but shows nothing, and Windar's registration is untouched.
toasts.APP_ID = "Windar.Tests"
toasts.register_hkey = lambda *args, **kwargs: None
toaster = toasts.Toaster(Path("none.ico"), on_open=print, on_complete=print)
now = datetime.now().astimezone()
notice = Notice(kind="start", key="k", at=now, title="Gym", when="9:00", day=now.date())
failed = []


def show():
    try:
        toaster.show(notice)
    except OSError as error:
        failed.append(error)


thread = threading.Thread(target=show)
thread.start()
thread.join()
raise SystemExit(str(failed[0]) if failed else 0)
"""


def test_toasts_can_be_shown_from_the_service_thread() -> None:
    """The toaster is made on the main thread and used on the service's. Own process: COM state lasts."""
    done = subprocess.run(  # noqa: S603
        [sys.executable, "-c", SHOW_FROM_ANOTHER_THREAD],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert done.returncode == 0, done.stderr
