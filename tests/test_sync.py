from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from wincal.cache import Cache
from wincal.config import AppConfig
from wincal.models import Calendar, Event, NewEvent, NewTask, Project, Scope, Section, Task
from wincal.services.errors import AuthRequired, ServiceError, ServiceUnavailable
from wincal.services.google_auth import GoogleAuth
from wincal.services.google_calendar import Saved
from wincal.services.secrets import GOOGLE_REFRESH_TOKEN, TODOIST_TOKEN, MemoryStore
from wincal.services.steps import Step, Steps
from wincal.services.todoist import SavedTask
from wincal.sync import SyncService
from wincal.visibility import Visibility

START, END = date(2026, 12, 1), date(2027, 1, 1)
CAL = Calendar(id="c", name="Uni", color="#34c76f", can_write=True)
OFF = Calendar(id="off", name="Holidays", color="#ff0000", can_write=False)


def event(i: str) -> Event:
    s = datetime(2026, 12, 9, 15, tzinfo=UTC)
    return Event(id=f"c:{i}", calendar_id="c", title=i, start=s, end=s + timedelta(hours=1), all_day=False)


def task(i: str, completed: bool = False) -> Task:
    return Task(id=i, content=i, due=date(2026, 12, 15), completed=completed)


class FakeGoogle:
    def __init__(self) -> None:
        self.fail: Exception | None = None
        self.fail_once: Exception | None = None
        self.calls = 0
        self.created: list[NewEvent] = []
        self.updated: list[tuple[str, NewEvent]] = []
        self.deleted: list[tuple[str, Scope]] = []

    def close_connection(self) -> None:
        pass

    def calendar_list(self) -> list[tuple[Calendar, bool]]:
        # "off" is not checked in Google Calendar: hidden unless the user turns it on.
        return [(c, True) for c in self.calendars()] + [(OFF, False)]

    def calendars(self, only_ids: list[str] | None = None) -> list[Calendar]:
        self.calls += 1
        if self.fail_once:
            error, self.fail_once = self.fail_once, None
            raise error
        if self.fail:
            raise self.fail
        return [CAL]

    def events(
        self, calendar_id: str, start: date, end: date, calendar: Calendar | None = None
    ) -> list[Event]:
        return [event("e1")]

    def create(
        self,
        new: NewEvent,
        attachments: list[dict[str, object]] | None = None,
        calendar: Calendar | None = None,
        event_id: str | None = None,
    ) -> Saved:
        self.created.append(new)
        self.attachments = attachments or []
        return Saved(event("new"), [Step("delete", "new", "c")])

    def update(
        self,
        original: Event,
        new: NewEvent,
        calendar: Calendar | None = None,
        scope: Scope = "one",
        new_id: str | None = None,
    ) -> Saved:
        if self.fail:
            raise self.fail
        event_id = original.id
        self.updated.append((event_id, new))
        return Saved(event(event_id.split(":")[1]).model_copy(update={"title": new.title}))

    def delete(self, event_id: str, *, scope: Scope = "one", notify: bool = False) -> Steps:
        self.deleted.append((event_id, scope))
        return []


class FakeDrive:
    def __init__(self) -> None:
        self.uploaded: list[Path] = []

    def close_connection(self) -> None:
        pass

    def upload(self, path: Path) -> dict[str, object]:
        self.uploaded.append(path)
        return {"fileUrl": f"https://drive/{path.name}", "title": path.name}


class FakeTodoist:
    def __init__(self) -> None:
        self.fail: Exception | None = None
        self.sent: list[tuple[str, bool]] = []
        self.active = [task("t1")]
        self.done = [task("t0", completed=True)]
        self.during_fetch: list[object] = []  # callables run while active_tasks is in progress
        self.updated: list[tuple[str, NewTask]] = []
        self.deleted: list[str] = []

    def close_connection(self) -> None:
        pass

    def __call__(self, token: str) -> "FakeTodoist":
        return self

    def check_token(self) -> None:
        if self.fail:
            raise self.fail

    def active_tasks(self) -> list[Task]:
        if self.fail:
            raise self.fail
        result = list(self.active)
        for action in self.during_fetch:
            action()  # type: ignore[operator]
        return result

    def completed_tasks(self, since: datetime, until: datetime) -> list[Task]:
        return self.done

    def set_completed(self, task_id: str, completed: bool, due: date | None = None) -> Steps:
        if self.fail:
            raise self.fail
        self.sent.append((task_id, completed))
        return [Step("complete", task_id, body={"completed": not completed})]

    def projects(self) -> list[Project]:
        return [Project(id="p0", name="Inbox", color="#808080", is_inbox=True)]

    def sections(self) -> list[Section]:
        return [Section(id="s1", project_id="p0", name="Errands")]

    def create_task(self, new: NewTask, key: str | None = None) -> SavedTask:
        return SavedTask(
            Task(id="t-new", content=new.content, due=new.due, completed=False, priority=new.priority)
        )

    def update_task(self, original: Task, new: NewTask) -> SavedTask:
        task_id = original.id
        self.updated.append((task_id, new))
        return SavedTask(
            Task(id=task_id, content=new.content, due=new.due, completed=False, priority=new.priority)
        )

    def delete_task(self, task_id: str) -> Steps:
        self.deleted.append(task_id)
        self.active = [t for t in self.active if t.id != task_id]
        return []


class Env:
    def __init__(self, tmp_path: Path) -> None:
        secret = tmp_path / "client_secret.json"
        secret.write_text('{"installed": {"client_id": "i", "client_secret": "s"}}')
        self.secrets = MemoryStore({TODOIST_TOKEN: "tok", GOOGLE_REFRESH_TOKEN: "r"})
        self.google = FakeGoogle()
        self.todoist = FakeTodoist()
        self.drive = FakeDrive()
        self.now = datetime(2026, 12, 15, 10, tzinfo=UTC)
        self.cache = Cache(tmp_path / "cache.sqlite3")
        self.sync = SyncService(
            AppConfig(refresh_minutes=5),
            self.cache,
            self.secrets,
            GoogleAuth(secret, self.secrets),
            todoist_factory=self.todoist,  # type: ignore[arg-type]
            google_factory=lambda _auth: self.google,  # type: ignore[arg-type,return-value]
            drive_factory=lambda _auth: self.drive,  # type: ignore[arg-type,return-value]
            visibility=Visibility(tmp_path / "visibility.json"),
            clock=lambda: self.now,
        )


@pytest.fixture
def env(tmp_path: Path) -> Env:
    return Env(tmp_path)


def test_fetches_both_sources(env: Env) -> None:
    snap = env.sync.load(START, END)
    assert [e.id for e in snap.events] == ["c:e1"]
    assert sorted(t.id for t in snap.tasks) == ["t0", "t1"]
    assert (snap.status.google, snap.status.todoist, snap.status.offline) == ("ok", "ok", False)


def test_serves_cache_while_fresh(env: Env) -> None:
    env.sync.load(START, END)
    env.sync.load(START, END)
    assert env.google.calls == 1
    env.now += timedelta(minutes=6)
    env.sync.load(START, END)
    assert env.google.calls == 2


def test_refetches_when_range_grows(env: Env) -> None:
    env.sync.load(START, END)
    env.sync.load(START, date(2027, 2, 1))
    assert env.google.calls == 2


def test_a_refresh_keeps_the_days_another_window_loaded(env: Env) -> None:
    env.sync.load(date(2026, 1, 1), date(2027, 1, 1))  # main window: the year
    env.sync.load(START, END, force=True)  # widget refresh: a few days
    cached = env.cache.load_snapshot()
    assert cached is not None
    assert (cached.range_start, cached.range_end) == (date(2026, 1, 1), date(2027, 1, 1))
    env.sync.load(date(2026, 3, 1), date(2026, 4, 1))
    assert env.google.calls == 2  # served from the kept range


def test_a_far_range_replaces_the_cached_one(env: Env) -> None:
    env.sync.load(START, END)
    env.sync.load(date(2030, 1, 1), date(2030, 2, 1))
    cached = env.cache.load_snapshot()
    assert cached is not None
    assert cached.range_start == date(2030, 1, 1)


def test_offline_falls_back_to_cache(env: Env) -> None:
    env.sync.load(START, END)
    env.now += timedelta(hours=1)
    env.google.fail = ServiceUnavailable("down")
    snap = env.sync.load(START, END)
    assert [e.id for e in snap.events] == ["c:e1"]
    assert snap.status.offline
    assert snap.status.updated_at == datetime(2026, 12, 15, 10, tzinfo=UTC)


def test_missing_credentials_are_reported(env: Env) -> None:
    env.secrets.values.clear()
    snap = env.sync.load(START, END)
    assert (snap.status.google, snap.status.todoist) == ("needs_auth", "needs_auth")


def test_expired_google_is_needs_auth(env: Env) -> None:
    env.google.fail = AuthRequired("expired")
    assert env.sync.load(START, END).status.google == "needs_auth"


def test_toggle_offline_is_queued_then_flushed(env: Env) -> None:
    env.sync.load(START, END)
    env.todoist.fail = ServiceUnavailable("down")
    assert env.sync.set_task_completed("t1", True) is False
    # The queued state shows even before it is sent.
    env.todoist.fail = None
    cached = env.sync.load(START, END)
    assert next(t for t in cached.tasks if t.id == "t1").completed
    env.now += timedelta(minutes=10)
    env.sync.load(START, END)
    assert env.todoist.sent == [("t1", True)]
    assert env.cache.changes() == {}


def test_toggle_online_updates_cache(env: Env) -> None:
    env.sync.load(START, END)
    assert env.sync.set_task_completed("t1", True) is True
    assert next(t for t in env.sync.load(START, END).tasks if t.id == "t1").completed


def test_create_event_is_added_to_cache(env: Env) -> None:
    env.sync.load(START, END)
    s = datetime(2026, 12, 17, 14, tzinfo=UTC)
    env.sync.create_event(
        NewEvent(calendar_id="c", title="x", start=s, end=s + timedelta(hours=1), all_day=False)
    )
    assert "c:new" in [e.id for e in env.sync.load(START, END).events]


def test_connect_todoist_validates_token(env: Env) -> None:
    env.todoist.fail = AuthRequired("bad")
    with pytest.raises(AuthRequired):
        env.sync.connect_todoist("wrong")
    env.todoist.fail = None
    env.sync.connect_todoist("  good  ")
    assert env.secrets.values[TODOIST_TOKEN] == "good"


def test_online_toggle_replaces_a_queued_one(env: Env) -> None:
    env.sync.load(START, END)
    env.todoist.fail = ServiceUnavailable("down")
    env.sync.set_task_completed("t1", True)  # queued offline
    env.todoist.fail = None
    env.sync.set_task_completed("t1", False)  # back online, the user changes their mind
    assert env.cache.changes() == {}
    env.now += timedelta(minutes=10)
    snap = env.sync.load(START, END)
    assert env.todoist.sent == [("t1", False)]  # the old "complete" is never sent
    assert not next(t for t in snap.tasks if t.id == "t1").completed


def test_expired_todoist_token_keeps_the_queue(env: Env) -> None:
    env.sync.load(START, END)
    env.todoist.fail = ServiceUnavailable("down")
    env.sync.set_task_completed("t1", True)
    env.todoist.fail = AuthRequired("revoked")
    env.now += timedelta(minutes=10)
    assert env.sync.load(START, END).status.todoist == "needs_auth"
    assert [(c.item_id, c.completed) for c in env.cache.changes().values()] == [("t1", True)]


def test_unexpected_error_keeps_cached_data(env: Env) -> None:
    env.sync.load(START, END)
    env.now += timedelta(minutes=10)
    env.google.fail = KeyError("odd payload")
    snap = env.sync.load(START, END)
    assert snap.status.google == "error"
    assert [e.id for e in snap.events] == ["c:e1"]


def test_a_failing_service_does_not_hold_back_the_others(env: Env) -> None:
    env.sync.load(START, END)
    env.now += timedelta(minutes=10)
    env.google.fail = ServiceUnavailable("down")
    env.todoist.active = [task("t1"), task("t2")]
    env.sync.load(START, END)
    cached = env.sync.cached_snapshot()  # what the notifications read
    assert cached is not None
    assert "t2" in {t.id for t in cached.tasks}
    assert [e.id for e in cached.events] == ["c:e1"]  # Google's last known events stay
    calls = env.google.calls
    env.google.fail = None
    assert not env.sync.load(START, END).status.offline  # not "fresh": tried again at once
    assert env.google.calls == calls + 1


def test_google_401_retries_once_with_a_fresh_token(env: Env) -> None:
    env.google.fail_once = AuthRequired("stale access token")
    assert env.sync.load(START, END).status.google == "ok"


def test_unreadable_cache_is_discarded(env: Env) -> None:
    env.sync.load(START, END)
    with env.cache._db:
        env.cache._db.execute('UPDATE snapshot SET payload = \'{"events": [{"id": 1}]}\'')
    assert env.cache.load_snapshot() is None
    assert env.sync.load(START, END).status.google == "ok"


def test_clock_going_back_refetches(env: Env) -> None:
    env.sync.load(START, END)
    env.now -= timedelta(hours=2)
    env.sync.load(START, END)
    assert env.google.calls == 2


def test_toggle_during_refresh_is_not_overwritten(env: Env) -> None:
    env.sync.load(START, END)
    env.now += timedelta(minutes=10)
    env.todoist.during_fetch.append(lambda: env.sync.set_task_completed("t1", True))
    snap = env.sync.load(START, END)  # Todoist answered with t1 still open
    assert next(t for t in snap.tasks if t.id == "t1").completed
    env.todoist.during_fetch.clear()
    assert next(t for t in env.sync.load(START, END).tasks if t.id == "t1").completed


def test_create_event_uploads_attachments_first(env: Env, tmp_path: Path) -> None:
    doc = tmp_path / "slides.pdf"
    doc.write_bytes(b"%PDF")
    s = datetime(2026, 12, 17, 14, tzinfo=UTC)
    new = NewEvent(calendar_id="c", title="Talk", start=s, end=s + timedelta(hours=1), all_day=False)
    env.sync.create_event(new, [doc])
    assert env.drive.uploaded == [doc]
    assert env.google.attachments == [{"fileUrl": "https://drive/slides.pdf", "title": "slides.pdf"}]


def test_created_task_shows_up_until_the_next_fetch(env: Env) -> None:
    env.sync.load(START, END)
    task_ = env.sync.create_task(NewTask(content="Buy milk", due=date(2026, 12, 16), priority=3))
    assert task_ is not None
    assert "t-new" in {t.id for t in env.sync.load(START, END).tasks}
    env.sync.create_task(NewTask(content="Someday"))
    snap = env.sync.load(START, END)  # a task without a date is listed apart
    assert [t.content for t in snap.undated] == ["Someday"]


def test_projects_need_todoist(env: Env) -> None:
    assert [p.name for p in env.sync.projects()] == ["Inbox"]
    env.secrets.delete(TODOIST_TOKEN)
    with pytest.raises(AuthRequired):
        env.sync.projects()


def test_hidden_calendars_projects_and_sections_are_left_out(env: Env, tmp_path: Path) -> None:
    env.todoist.active = [
        Task(id="a", content="a", due=date(2026, 12, 15), completed=False, project_id="p0"),
        Task(id="b", content="b", due=date(2026, 12, 15), completed=False, project_id="p0", section_id="s1"),
        Task(id="c", content="c", due=date(2026, 12, 15), completed=False, project_id="p1"),
    ]
    env.todoist.done = []
    shown = env.sync.load(START, END, force=True)
    assert [c.id for c in shown.calendars] == ["c"]  # "off" is unchecked in Google Calendar
    assert sorted(t.id for t in shown.tasks) == ["a", "b", "c"]

    env.sync.set_shown("google:off", True)
    env.sync.set_shown("google:c", False)
    env.sync.set_shown("todoist:section:s1", False)
    env.sync.set_shown("todoist:project:p1", False)
    shown = env.sync.load(START, END, force=True)
    assert [c.id for c in shown.calendars] == ["off"]
    assert [t.id for t in shown.tasks] == ["a"]

    # The choice is kept on disk.
    assert Visibility(tmp_path / "visibility.json").shown("google:c") is False


def test_show_options_list_every_service(env: Env) -> None:
    env.sync.set_shown("todoist:section:s1", False)
    options = env.sync.show_options()
    google = options["google"]
    assert google is not None
    assert [(o.key, o.shown) for o in google] == [("google:c", True), ("google:off", False)]
    todoist = options["todoist"]
    assert todoist is not None
    assert todoist[0].key == "todoist:project:p0"
    assert [(s.key, s.name, s.shown) for s in todoist[0].children] == [
        ("todoist:section:s1", "Errands", False)
    ]
    assert options["links"] == []

    env.secrets.delete(TODOIST_TOKEN)
    assert env.sync.show_options()["todoist"] is None


def _new_event(title: str = "Moved", calendar_id: str = "c") -> NewEvent:
    s = datetime(2026, 12, 10, 9, tzinfo=UTC)
    return NewEvent(calendar_id=calendar_id, title=title, start=s, end=s + timedelta(hours=1), all_day=False)


def test_update_event_replaces_it_in_the_cache(env: Env) -> None:
    env.sync.load(START, END)
    env.sync.update_event(event("e1"), _new_event())
    assert env.google.updated[0][0] == "c:e1"
    snap = env.sync.load(START, END)
    assert [(e.id, e.title) for e in snap.events] == [("c:e1", "Moved")]


def test_delete_event_drops_it_from_the_cache(env: Env) -> None:
    env.sync.load(START, END)
    env.sync.delete_event("c:e1")
    assert env.google.deleted == [("c:e1", "one")]
    assert env.sync.load(START, END).events == []


def test_events_of_calendar_links_are_read_only(env: Env) -> None:
    with pytest.raises(ServiceError, match="cannot be changed"):
        env.sync.delete_event("ics:feed:uid")
    assert env.google.deleted == []


def test_update_task_and_dropping_its_date(env: Env) -> None:
    env.sync.load(START, END)
    changed = env.sync.update_task(task("t1"), NewTask(content="Renamed", due=date(2026, 12, 16)))
    assert changed is not None
    assert changed.content == "Renamed"
    assert [t.content for t in env.sync.load(START, END).tasks if t.id == "t1"] == ["Renamed"]
    env.sync.update_task(task("t1"), NewTask(content="Someday"))
    snap = env.sync.load(START, END)
    assert "t1" not in {t.id for t in snap.tasks}
    assert [t.id for t in snap.undated] == ["t1"]


def test_delete_task(env: Env) -> None:
    env.sync.load(START, END)
    env.sync.delete_task("t1")
    assert env.todoist.deleted == ["t1"]
    assert "t1" not in {t.id for t in env.sync.load(START, END).tasks}


def test_a_deletion_during_a_refresh_is_not_undone(env: Env) -> None:
    env.sync.load(START, END)
    env.todoist.during_fetch.append(lambda: env.sync.delete_task("t1"))
    snap = env.sync.load(START, END, force=True)
    assert "t1" not in {t.id for t in snap.tasks}
