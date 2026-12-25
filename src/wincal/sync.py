"""Combines both sources into one Snapshot, with cache fallback, a queue for changes made offline, and
the way back from every change (undo)."""

import logging
import threading
import uuid
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from functools import partial
from pathlib import Path
from typing import Any

from .account_ids import FIRST, account_id_of
from .accounts import Account, Accounts, without_doubles
from .cache import Cache
from .changes import TEMP_PREFIX, Change, Service, event_preview, merge, preview, task_preview, words_filter
from .config import AppConfig
from .history import Entry, History
from .models import (
    AccountStatus,
    Answer,
    Calendar,
    Event,
    NewEvent,
    NewTask,
    Project,
    Scope,
    SearchResult,
    SeriesInfo,
    ServiceState,
    ShowOption,
    Snapshot,
    SourceStatus,
    Task,
)
from .services import github
from .services.app_keys import AppKeys
from .services.errors import AuthRequired, Conflict, Forbidden, ServiceError, ServiceUnavailable
from .services.event_api import NO_ATTACHMENTS, NO_FREE_BUSY_HERE, Busy
from .services.github import GitHubAuth, GitHubClient
from .services.google_auth import GoogleAuth
from .services.google_calendar import GoogleCalendarClient, Saved, local_midnight, new_event_id
from .services.google_drive import GoogleDriveClient
from .services.ics import CALENDAR_PREFIX, IcsService
from .services.journal import Journal
from .services.secrets import GITHUB_SIGN_IN, GITHUB_TOKEN, TODOIST_SIGN_IN, TODOIST_TOKEN, SecretStore
from .services.steps import Steps
from .services.todoist import TodoistAuth, TodoistClient
from .visibility import Visibility, google_key, ics_key, project_key, section_key

log = logging.getLogger(__name__)

Clock = Callable[[], datetime]

MAX_KEPT_SPAN = timedelta(days=731)
"""A refresh keeps the cached days too (widget and main window ask for different ranges), up to this span."""
SEARCH_FROM = date(1990, 1, 1)
SEARCH_AHEAD = timedelta(days=3660)
LINK_SEARCH_SPAN = timedelta(days=1830)
"""How far a search looks each way in calendars from links, which are read whole."""
HISTORY_KEPT = timedelta(minutes=10)
"""How long a search reuses the completed tasks it downloaded."""
_NAMES = {"google": "Google Calendar", "todoist": "Todoist"}
GITHUB_READ_ONLY = "Windar only reads from GitHub. Open it there to change it."
OTHER_ACCOUNT = "An event cannot move to another account. Add it there and delete it here."
type Listed = list[tuple[Calendar, bool]]
"""Calendars, and whether each is checked in its service."""
TodoistFactory = Callable[[str | Callable[[], str]], TodoistClient]
GoogleFactory = Callable[[GoogleAuth], GoogleCalendarClient]
GitHubFactory = Callable[[str | Callable[[], str]], GitHubClient]
DriveFactory = Callable[[GoogleAuth], GoogleDriveClient]


def _google_client(auth: GoogleAuth) -> GoogleCalendarClient:
    return GoogleCalendarClient(auth.access_token)


def _drive_client(auth: GoogleAuth) -> GoogleDriveClient:
    return GoogleDriveClient(auth.access_token)


class SyncService:
    """Thread-safe: the UI calls it from pywebview worker threads."""

    def __init__(
        self,
        config: AppConfig,
        cache: Cache,
        secrets: SecretStore,
        google_auth: GoogleAuth,
        *,
        todoist_factory: TodoistFactory = TodoistClient,
        google_factory: GoogleFactory = _google_client,
        drive_factory: DriveFactory = _drive_client,
        github_factory: GitHubFactory = GitHubClient,
        ics: IcsService | None = None,
        visibility: Visibility | None = None,
        accounts_file: Path | None = None,
        app_keys: AppKeys | None = None,
        clock: Clock = lambda: datetime.now(UTC),
    ) -> None:
        """`google_auth`: the first Google account. `accounts_file`: where the others are listed.
        `app_keys`: Windar's own, for Todoist, GitHub and the accounts after the first."""
        self._ics = ics
        self._visibility = visibility
        self._config = config
        self._cache = cache
        self._secrets = secrets
        self._google_auth = google_auth
        first = Account(
            FIRST, "google", "", google_auth, google_factory(google_auth), drive_factory(google_auth)
        )
        self.accounts = Accounts(first, secrets, accounts_file, app_keys)
        self._todoist_factory = todoist_factory
        self._todoist_auth = TodoistAuth(self.accounts.app_keys.todoist, secrets, TODOIST_SIGN_IN)
        self._github_factory = github_factory
        self._github_auth = GitHubAuth(self.accounts.app_keys.github, secrets, GITHUB_SIGN_IN)
        self._clock = clock
        # _fetch_lock: one refresh at a time. _lock: short cache read-modify-writes, never held over the
        # network, so a slow refresh does not block a task toggle.
        self._fetch_lock = threading.Lock()
        self._lock = threading.RLock()
        self._todoist_signing_in = threading.Lock()  # one browser page at a time
        self._todoist_client: tuple[str, TodoistClient] | None = None
        self._github_client: tuple[str, GitHubClient] | None = None
        # Changes made while a refresh is running, reapplied to its (older) result.
        self._recent_toggles: dict[str, bool] = {}
        self._recent_events: list[Event] = []
        self._recent_tasks: list[Task] = []
        self._recent_removed: set[str] = set()
        self._reload_wanted = False
        # One change at a time, held over the network: the queue must go out in order. Taken before _lock.
        self._write_lock = threading.RLock()
        self._history = History()
        self._new_ids: dict[str, str] = {}  # items whose id changed while a window may still show them
        self._completed: tuple[datetime, list[Task]] | None = None

    def close(self) -> None:
        self._github_auth.give_up()
        with self._lock:
            if self._todoist_client:
                self._todoist_client[1].close_connection()
                self._todoist_client = None
            if self._github_client:
                self._github_client[1].close_connection()
                self._github_client = None
        self.accounts.close()
        if self._ics:
            self._ics.close_connection()

    # ---- reading -------------------------------------------------------------------------------

    def use_config(self, config: AppConfig) -> None:
        """The settings changed."""
        self._config = config

    def load(self, start: date, end: date, *, force: bool = False) -> Snapshot:
        """Snapshot for [start, end). Served from cache while fresh, otherwise fetched."""
        with self._fetch_lock:
            cached = self._cache.load_snapshot()
            age = self._clock() - cached.fetched_at if cached else None
            # A negative age means the clock went back: treat as stale.
            fresh = age is not None and timedelta(0) <= age < timedelta(minutes=self._config.refresh_minutes)
            if cached is not None and fresh and not force and cached.covers(start, end):
                return self._with_pending(cached.snapshot)
            if cached is not None:
                wider = (min(start, cached.range_start), max(end, cached.range_end))
                if wider[1] - wider[0] <= MAX_KEPT_SPAN:
                    start, end = wider
            return self._fetch(start, end, cached.snapshot if cached else None)

    def _fetch(self, start: date, end: date, previous: Snapshot | None) -> Snapshot:
        self._send_queued()
        now = self._clock()
        with self._lock:
            self._recent_toggles.clear()
            self._recent_events.clear()
            self._recent_tasks.clear()
            self._recent_removed.clear()
            self._reload_wanted = False
        offline = False
        messages: list[str] = []

        signed_out: list[str] = []
        google_state, account_offline, calendars, events = self._fetch_accounts(
            start, end, previous, messages, signed_out
        )
        offline |= account_offline

        ics_offline, ics_calendars, ics_events = self._fetch_ics(start, end, previous, messages)
        offline |= ics_offline
        github_offline, github_calendars, github_events, reviews = self._fetch_github(
            start, end, previous, messages, signed_out
        )
        offline |= github_offline
        calendars = [*calendars, *ics_calendars, *github_calendars]
        events = [*events, *ics_events, *github_events]

        todoist_state, tasks = self._fetch_todoist(start, end)
        if todoist_state in ("error", "offline"):
            offline |= todoist_state == "offline"
            messages.append("Todoist unavailable")
            known = [*previous.tasks, *previous.undated] if previous else []
            tasks = [t for t in known if not github.is_github(t.id)]
        tasks = [*tasks, *reviews]

        def public(state: str) -> ServiceState:
            return "error" if state == "offline" else state  # type: ignore[return-value]

        status = SourceStatus(
            google=public(google_state),
            todoist=public(todoist_state),
            offline=offline,
            updated_at=now if not messages else (previous.status.updated_at if previous else None),
            message="; ".join([*messages, *signed_out]) or None,
        )
        snapshot = merge(Snapshot(calendars=calendars, events=events, status=status), tasks=tasks)
        with self._lock:
            snapshot = merge(
                snapshot,
                completed=self._recent_toggles,
                events=self._recent_events,
                tasks=self._recent_tasks,
                removed=self._recent_removed,
            )
            # With a service down, still keep what the others gave (notifications read the cache), but
            # as already stale, so the next load tries again.
            stale = now - timedelta(minutes=self._config.refresh_minutes)
            again = bool(messages) or self._reload_wanted
            self._cache.save_snapshot(snapshot, start, end, stale if again else now)
        return self._with_pending(snapshot)

    def _fetch_ics(
        self, start: date, end: date, previous: Snapshot | None, messages: list[str]
    ) -> tuple[bool, list[Calendar], list[Event]]:
        """Calendars from iCal links. A feed that fails keeps its last known events."""
        if self._ics is None:
            return False, [], []
        offline = False
        calendars: list[Calendar] = []
        events: list[Event] = []
        for feed in self._ics.feeds():
            if not self._shown(ics_key(feed.calendar.id)):
                continue
            calendars.append(feed.calendar)
            try:
                events.extend(self._ics.events(feed, start, end))
            except ServiceError as exc:
                offline |= isinstance(exc, ServiceUnavailable)
                log.warning("Calendar link %s failed: %s", feed.name, exc)
                messages.append(f"{feed.name} unavailable")
                if previous:
                    events.extend(e for e in previous.events if e.calendar_id == feed.calendar.id)
        return offline, calendars, events

    def _fetch_github(
        self,
        start: date,
        end: date,
        previous: Snapshot | None,
        messages: list[str],
        signed_out: list[str],
    ) -> tuple[bool, list[Calendar], list[Event], list[Task]]:
        """The chosen repositories as calendars, and the reviews asked of the user as tasks. What fails
        keeps what was last known."""
        client = self._github()
        repositories = self._github_shown()
        if not repositories:
            return False, [], [], []
        if client is None:  # disconnecting forgets the chosen ones: the sign-in has ended
            signed_out.append(self._github_ended())
            return False, [], [], []
        with ThreadPoolExecutor(max_workers=4) as pool:
            reading = [pool.submit(self._github_events, client, name) for name in repositories]
            asked = pool.submit(client.reviews, repositories) if self._github_kind("reviews") else None
        offline = False
        ended = False
        events: list[Event] = []
        reviews: list[Task] = []
        for name, answer in zip(repositories, reading, strict=True):
            try:
                events += [e for e in answer.result() if _in_days(e, start, end)]
            except AuthRequired:
                ended = True
            except ServiceError as exc:
                away = isinstance(exc, ServiceUnavailable)
                offline |= away
                log.warning("A GitHub repository could not be read: %s", exc)
                _add_once(messages, "GitHub unavailable" if away else f"{name} unavailable")
                old = previous.events if previous else []
                events += [e for e in old if e.calendar_id == github.PREFIX + name]
        try:
            reviews = asked.result() if asked else []
        except AuthRequired:
            ended = True
        except ServiceError as exc:
            offline |= isinstance(exc, ServiceUnavailable)
            log.warning("GitHub's reviews could not be read: %s", exc)
            _add_once(messages, "GitHub unavailable")
            shown = {github.PREFIX + name for name in repositories}
            old_tasks = previous.undated if previous else []
            reviews = [t for t in old_tasks if t.project_id in shown]
        if ended:
            self._github_auth.invalidate()  # GitHub may have dropped it before its hours were over
            signed_out.append(self._github_ended())
        return offline, [github.calendar_of(name) for name in repositories], events, reviews

    def _github_ended(self) -> str:
        if self._secrets.get(GITHUB_TOKEN) is None:
            return "GitHub needs you to sign in again"
        return "GitHub needs a new token"

    def _github_events(self, client: GitHubClient, repository: str) -> list[Event]:
        milestones = client.milestones(repository) if self._github_kind("milestones") else []
        releases = client.releases(repository) if self._github_kind("releases") else []
        return [*milestones, *releases]

    def _fetch_todoist(self, start: date, end: date) -> tuple[str, list[Task]]:
        if not self._config.todoist_enabled:
            return "disabled", []
        try:
            client = self._todoist()
            if client is None:
                return "needs_auth", []
            active = client.active_tasks()
            today = self._clock().astimezone().date()
            # Completed tasks only matter for days already passed or close: keep the API calls few.
            done = client.completed_tasks(
                local_midnight(start), local_midnight(min(end, today + timedelta(days=8)))
            )
        except AuthRequired:
            self._todoist_auth.invalidate()  # Todoist may have dropped it before its hour was over
            return "needs_auth", []
        except ServiceUnavailable:
            log.warning("Todoist unreachable", exc_info=True)
            return "offline", []
        except Exception:
            log.exception("Todoist error")
            return "error", []
        by_id = {t.id: t for t in done}
        by_id.update({t.id: t for t in active})  # an active (reopened) task wins over an old completion
        return "ok", [t for t in by_id.values() if self._task_shown(t)]

    # ---- the calendar accounts -----------------------------------------------------------------

    def _enabled(self) -> list[Account]:
        return [a for a in self.accounts.all() if a.service != "google" or self._config.google_enabled]

    @staticmethod
    def _ask[T](account: Account, question: Callable[[], T]) -> tuple[str, T | None]:
        """The answer, or what is wrong with the account."""
        for attempt in range(2):
            try:
                return "ok", question()
            except AuthRequired:
                # A 401 can come from a cached access token the service already dropped: refresh once.
                account.auth.invalidate()
                if attempt or not account.auth.is_authorized():
                    return "needs_auth", None
            except ServiceUnavailable:
                log.warning("%s unreachable", account.id, exc_info=True)
                return "offline", None
            except Exception:
                log.exception("%s error", account.id)
                return "error", None
        return "needs_auth", None

    def _fetch_accounts(
        self,
        start: date,
        end: date,
        previous: Snapshot | None,
        messages: list[str],
        signed_out: list[str],
    ) -> tuple[str, bool, list[Calendar], list[Event]]:
        """The state of Google, whether some account was offline, and the calendars and events of all.
        An account that fails keeps its last known events."""
        accounts = [a for a in self._enabled() if a.auth.is_authorized()]
        states: dict[str, str] = {}
        with ThreadPoolExecutor(max_workers=4) as pool:
            lists = pool.map(lambda a: self._ask(a, a.client.calendar_list), accounts)
            listed: list[tuple[Account, Listed]] = []
            for account, (state, found) in zip(accounts, lists, strict=True):
                states[account.id] = state
                kept = _of_account(previous, account.id)[0] if state in ("offline", "error") else []
                listed.append((account, found or [(c, True) for c in kept]))
            doubles = without_doubles(listed)
            shown = [
                [c for c, selected in found if c.id not in doubles and self._calendar_shown(c, selected)]
                for _, found in listed
            ]

            def read(account: Account, calendars: list[Calendar]) -> tuple[str, list[Event] | None]:
                if states[account.id] != "ok":
                    return states[account.id], None
                return self._ask(
                    account,
                    lambda: [e for c in calendars for e in account.client.events(c.id, start, end, c)],
                )

            answers = list(pool.map(read, accounts, shown))
        calendars: list[Calendar] = []
        events: list[Event] = []
        for account, own, (state, found_events) in zip(accounts, shown, answers, strict=True):
            states[account.id] = state
            if state == "ok":
                calendars += own
                events += found_events or []
            elif state == "needs_auth":
                if account.id != FIRST:
                    signed_out.append(f"{account.label} needs you to sign in again")
            else:
                messages.append(f"{account.label} unavailable")
                old = _of_account(previous, account.id)
                calendars += old[0]
                events += old[1]
        google = [states[a.id] for a in accounts if a.service == "google"]
        return self._google_state(google), "offline" in states.values(), calendars, events

    def _google_state(self, states: list[str]) -> str:
        """One state for all the Google accounts: the first trouble, unless only some are signed out."""
        if not self._config.google_enabled:
            return "disabled"
        if not states:
            return "needs_auth" if self._google_auth.is_configured() else "needs_setup"
        connected = "ok" if "ok" in states else "needs_auth"
        return next((s for s in states if s in ("offline", "error")), connected)

    # ---- what to show --------------------------------------------------------------------------

    def _shown(self, key: str, default: bool = True) -> bool:
        return self._visibility.shown(key, default) if self._visibility else default

    def _calendar_shown(self, calendar: Calendar, selected: bool) -> bool:
        """Default: the calendars listed in config.toml, else those checked in their service."""
        ids = self._config.google_calendar_ids if account_id_of(calendar.id) == FIRST else []
        return self._shown(google_key(calendar.id), calendar.id in ids if ids else selected)

    def _account_options(self) -> dict[str, list[ShowOption] | None]:
        """By account, its calendars. None: they could not be listed."""
        accounts = self.accounts.connected()
        if not accounts:
            return {}
        with ThreadPoolExecutor(max_workers=4) as pool:
            lists = list(pool.map(lambda a: self._ask(a, a.client.calendar_list)[1], accounts))
        doubles = without_doubles([(a, found or []) for a, found in zip(accounts, lists, strict=True)])
        return {
            account.id: None
            if found is None
            else [
                ShowOption(
                    key=google_key(c.id),
                    name=c.name,
                    color=c.color,
                    shown=self._calendar_shown(c, s),
                    account=account.id,
                )
                for c, s in found
                if c.id not in doubles
            ]
            for account, found in zip(accounts, lists, strict=True)
        }

    def _task_shown(self, task: Task) -> bool:
        if task.project_id and not self._shown(project_key(task.project_id)):
            return False
        return not (task.section_id and not self._shown(section_key(task.section_id)))

    def show_options(self) -> dict[str, list[ShowOption] | None]:
        """For each connected service, what it holds and whether the widget shows it.
        A service that is not connected, or cannot be reached, is None."""
        by_account = self._account_options()
        google_ids = [a.id for a in self.accounts.all() if a.service == "google"]
        google_lists = [found for i in google_ids if (found := by_account.get(i)) is not None]
        google = [option for found in google_lists for option in found] if google_lists else None
        others = [o for i, found in by_account.items() if i not in google_ids for o in found or []]
        todoist: list[ShowOption] | None = None
        client = self._todoist()
        if client is not None:
            try:
                sections = client.sections()
                todoist = [
                    ShowOption(
                        key=project_key(p.id),
                        name=p.name,
                        color=p.color,
                        shown=self._shown(project_key(p.id)),
                        children=[
                            ShowOption(
                                key=section_key(s.id), name=s.name, shown=self._shown(section_key(s.id))
                            )
                            for s in sections
                            if s.project_id == p.id
                        ],
                    )
                    for p in client.projects()
                ]
            except ServiceError:
                log.warning("Could not list Todoist projects", exc_info=True)
        links = [
            ShowOption(
                key=ics_key(f.calendar.id),
                name=f.name,
                color=f.color,
                shown=self._shown(ics_key(f.calendar.id)),
            )
            for f in (self._ics.feeds() if self._ics else [])
        ]
        connected = self.github_connected()
        kinds = [
            ShowOption(key=github.KIND_PREFIX + kind, name=name, shown=self._github_kind(kind))
            for kind, (name, _) in github.KINDS.items()
        ]
        return {
            "google": google,
            "todoist": todoist,
            "links": links,
            "accounts": others,
            "github": [self._github_option(name) for name in self._github_chosen()] if connected else None,
            "githubKinds": kinds if connected else None,
        }

    def _github_chosen(self) -> list[str]:
        """The repositories the user picked, also those hidden for now."""
        keys = self._visibility.chosen(github.PREFIX) if self._visibility else []
        return [key.removeprefix(github.PREFIX) for key in keys if github.is_key(key)]

    def _github_shown(self) -> list[str]:
        return [name for name in self._github_chosen() if self._shown(github.PREFIX + name, False)]

    def _github_kind(self, kind: github.Kind) -> bool:
        return self._shown(github.KIND_PREFIX + kind, github.KINDS[kind][1])

    def _github_option(self, repository: str) -> ShowOption:
        key = github.PREFIX + repository
        color = github.color_of(repository)
        return ShowOption(key=key, name=repository, color=color, shown=self._shown(key, False))

    def github_repositories(self) -> list[ShowOption]:
        """Every repository to choose from: the chosen ones, then the others, the latest used first."""
        client = self._github()
        if client is None:
            raise AuthRequired("GitHub is not connected")
        try:
            found = client.repositories()
        except AuthRequired as exc:
            self._github_auth.invalidate()
            raise AuthRequired(self._github_ended()) from exc
        except ServiceError as exc:
            log.warning("Could not list the GitHub repositories", exc_info=True)
            raise ServiceError("GitHub unavailable") from exc
        return [self._github_option(name) for name in dict.fromkeys([*self._github_chosen(), *found])]

    def forget_shown(self, key: str) -> None:
        """Undo the choice of showing or hiding it."""
        if self._visibility is not None:
            self._visibility.forget(key)

    def set_shown(self, key: str, shown: bool) -> None:
        if self._visibility is None:
            raise RuntimeError("Showing and hiding is not available")
        self._visibility.set(key, shown)

    def _todoist(self) -> TodoistClient | None:
        """One client (one connection pool) per token, rebuilt when the token changes. The sign-in is one:
        its client asks for the token of the moment."""
        signed_in = self._todoist_auth.is_authorized()
        token = TODOIST_SIGN_IN if signed_in else self._secrets.get(TODOIST_TOKEN)
        with self._lock:
            if self._todoist_client and self._todoist_client[0] != token:
                self._todoist_client[1].close_connection()
                self._todoist_client = None
            if token and self._todoist_client is None:
                self._todoist_client = (
                    token,
                    self._todoist_factory(self._todoist_auth.access_token if signed_in else token),
                )
            return self._todoist_client[1] if self._todoist_client else None

    def _github(self) -> GitHubClient | None:
        """Like _todoist."""
        signed_in = self._github_auth.is_authorized()
        token = GITHUB_SIGN_IN if signed_in else self._secrets.get(GITHUB_TOKEN)
        with self._lock:
            if self._github_client and self._github_client[0] != token:
                self._github_client[1].close_connection()
                self._github_client = None
            if token and self._github_client is None:
                self._github_client = (
                    token,
                    self._github_factory(self._github_auth.access_token if signed_in else token),
                )
            return self._github_client[1] if self._github_client else None

    def _connected_todoist(self) -> TodoistClient:
        client = self._todoist()
        if client is None:
            raise AuthRequired("Todoist is not connected")
        return client

    def cached_snapshot(self) -> Snapshot | None:
        """The last fetched data, without going to the network (for notifications)."""
        cached = self._cache.load_snapshot()
        return self._with_pending(cached.snapshot) if cached else None

    def _with_pending(self, snapshot: Snapshot) -> Snapshot:
        """With the changes still to be sent, and what can be undone."""
        changes = self._cache.changes()
        for change in changes.values():
            snapshot = preview(snapshot, change)
        undo, redo = self._history.undo, self._history.redo
        status = snapshot.status.model_copy(
            update={
                "pending": len(changes),
                "problems": self._cache.problems(),
                "undo": undo[-1].label if undo else None,
                "redo": redo[-1].label if redo else None,
            }
        )
        return snapshot.model_copy(update={"status": status})

    # ---- searching -----------------------------------------------------------------------------

    def search(self, query: str) -> SearchResult:
        """Every event (years back and ahead) and task with all the words of `query` in its title, place,
        notes, guests or labels. Asks the services: a snapshot holds only some months."""
        matches = words_filter(query)
        if not matches(query):
            return SearchResult()
        unavailable: list[str] = []
        with ThreadPoolExecutor(max_workers=4) as pool:
            accounts = pool.submit(self._search_accounts, query, unavailable)
            links = pool.submit(self._search_links, matches, unavailable)
            tasks = pool.submit(self._search_todoist, matches, unavailable)
            from_github = pool.submit(self._search_github, matches, unavailable)
        github_events, reviews = from_github.result()
        return SearchResult(
            events=[*accounts.result(), *links.result(), *github_events],
            tasks=[*tasks.result(), *reviews],
            unavailable=unavailable,
        )

    def _search_accounts(self, query: str, unavailable: list[str]) -> list[Event]:
        today = self._clock().astimezone().date()
        accounts = [a for a in self._enabled() if a.auth.is_authorized()]
        listed: list[tuple[Account, Listed]] = []
        for account in accounts:
            state, found = self._ask(account, account.client.calendar_list)
            listed.append((account, found or []))
            if state != "ok":
                unavailable.append(account.label)
        doubles = without_doubles(listed)
        places = [
            (account, c)
            for account, found in listed
            for c, selected in found
            if c.id not in doubles and self._calendar_shown(c, selected)
        ]

        def search(place: tuple[Account, Calendar]) -> list[Event]:
            account, calendar = place
            until = today + SEARCH_AHEAD
            try:
                return account.client.search(query, calendar, SEARCH_FROM, until, today)
            except ServiceError:
                log.warning("%s could not be searched", account.id, exc_info=True)
                if account.label not in unavailable:
                    unavailable.append(account.label)
                return []

        with ThreadPoolExecutor(max_workers=4) as pool:
            return [event for events in pool.map(search, places) for event in events]

    def _search_links(self, matches: Callable[..., bool], unavailable: list[str]) -> list[Event]:
        today = self._clock().astimezone().date()
        found: list[Event] = []
        for feed in self._ics.feeds() if self._ics else []:
            if self._ics is None or not self._shown(ics_key(feed.calendar.id)):
                continue
            try:
                events = self._ics.events(feed, today - LINK_SEARCH_SPAN, today + LINK_SEARCH_SPAN)
            except ServiceError:
                log.warning("Calendar link %s could not be searched", feed.name, exc_info=True)
                unavailable.append(feed.name)
                continue
            found += [e for e in events if matches(e.title, e.location, e.description)]
        return found

    def _search_github(
        self, matches: Callable[..., bool], unavailable: list[str]
    ) -> tuple[list[Event], list[Task]]:
        client = self._github()
        repositories = self._github_shown()
        if client is None or not repositories:
            return [], []
        try:
            with ThreadPoolExecutor(max_workers=4) as pool:
                read = list(pool.map(lambda name: self._github_events(client, name), repositories))
            reviews = client.reviews(repositories) if self._github_kind("reviews") else []
        except ServiceError:
            log.warning("GitHub could not be searched", exc_info=True)
            unavailable.append("GitHub")
            return [], []
        events = [e for found in read for e in found if matches(e.title, e.calendar_name, e.description)]
        return events, [t for t in reviews if matches(t.content)]

    def _search_todoist(self, matches: Callable[..., bool], unavailable: list[str]) -> list[Task]:
        client = self._todoist() if self._config.todoist_enabled else None
        if client is None:
            return []
        now = self._clock()
        try:
            active = client.active_tasks()
            if self._completed is None or not timedelta(0) <= now - self._completed[0] < HISTORY_KEPT:
                self._completed = (now, client.history(now))
        except ServiceError:
            log.warning("Todoist could not be searched", exc_info=True)
            unavailable.append(_NAMES["todoist"])
            return []
        by_id = {t.id: t for t in [*self._completed[1], *active]}  # an open task wins over an old completion
        return [
            t
            for t in by_id.values()
            if self._task_shown(t) and matches(t.content, t.description, " ".join(t.labels))
        ]

    # ---- writing -------------------------------------------------------------------------------

    def set_task_completed(self, task_id: str, completed: bool) -> bool:
        """Returns True if sent now, False if queued because Todoist is unreachable."""
        with self._write_lock:
            task_id = self._real_id(task_id)
            for place, waiting in self._cache.changes().items():
                if waiting.kind == "complete_task" and waiting.item_id == task_id and not waiting.log:
                    self._cache.set_change(place, None)  # this newer choice replaces it
                    self._history.sent(place, [])
            task = self._find_task(task_id)
            change = Change(
                kind="complete_task",
                key=uuid.uuid4().hex,
                item_id=task_id,
                label=f"{'Complete' if completed else 'Reopen'} {_quoted(task.content if task else 'task')}",
                task=task,
                completed=completed,
            )
            return self._submit(change)

    def create_event(self, new: NewEvent, files: list[Path] | None = None) -> Event:
        """Create a Google event, first uploading `files` to Drive as its attachments."""
        key = new_event_id()
        event_id = f"{new.calendar_id}:{key}"
        change = Change(
            kind="create_event", key=key, item_id=event_id, label=f"Add {_quoted(new.title)}", new_event=new
        )
        self._submit(change, files)
        return self._find_event(event_id) or event_preview(
            new, event_id, self._cached_calendar(new.calendar_id)
        )

    def create_task(self, new: NewTask) -> Task:
        """Add a Todoist task."""
        key = uuid.uuid4().hex
        task_id = TEMP_PREFIX + key
        if new.parent_id:
            new = new.model_copy(update={"parent_id": self._real_id(new.parent_id)})
        change = Change(
            kind="create_task", key=key, item_id=task_id, label=f"Add {_quoted(new.content)}", new_task=new
        )
        self._submit(change)
        return self._find_task(self._real_id(task_id)) or task_preview(new, task_id)

    def update_event(self, original: Event, new: NewEvent, scope: Scope = "one") -> Event:
        """Change a Google event; of a series, this occurrence, this and the following ones, or all.
        `original` is the event as the user opened it; raises Conflict if the same thing changed
        elsewhere since."""
        self._check_can_change(original.id)
        if account_id_of(original.id) != account_id_of(new.calendar_id):
            raise ServiceError(OTHER_ACCOUNT)
        google_id = original.id.rpartition(":")[2]
        change = Change(
            kind="update_event",
            key=new_event_id(),
            item_id=original.id,
            label=f"Change {_quoted(original.title)}",
            event=original,
            new_event=new,
            scope=scope,
        )
        self._submit(change)
        found = self._find_event(self._real_id(f"{new.calendar_id}:{google_id}"))
        return found or event_preview(new, original.id, self._cached_calendar(new.calendar_id), original)

    def delete_event(self, event_id: str, *, scope: Scope = "one", notify: bool = False) -> None:
        """Delete a Google event, or of its series this one and the following ones, or all.
        `notify`: Google emails the guests."""
        self._check_can_change(event_id)
        event_id = self._real_id(event_id)
        event = self._find_event(event_id)
        change = Change(
            kind="delete_event",
            key=uuid.uuid4().hex,
            item_id=event_id,
            label=f"Delete {_quoted(event.title if event else 'event')}",
            event=event,
            scope=scope,
            notify=notify,
        )
        self._submit(change)

    def answer_event(self, event_id: str, answer: Answer, scope: Scope = "one") -> None:
        """Answer an invitation. A declined event leaves the calendar."""
        self._check_can_change(event_id)
        event_id = self._real_id(event_id)
        event = self._find_event(event_id)
        change = Change(
            kind="answer_event",
            key=uuid.uuid4().hex,
            item_id=event_id,
            label=f"Answer to {_quoted(event.title if event else 'invitation')}",
            event=event,
            scope=scope,
            answer=answer,
        )
        self._submit(change)

    def event_series(self, event_id: str) -> SeriesInfo:
        """How the series of an event repeats."""
        self._check_can_change(event_id)
        return self.accounts.of(event_id).client.series(self._real_id(event_id))

    def busy(self, emails: list[str], start: datetime, end: datetime) -> Busy:
        """When these people are busy, as far as they share it. None: not known. Google knows it for the
        addresses of its own users, so any Google account can ask."""
        google = next((a for a in self.accounts.connected() if a.service == "google"), None)
        if google is None:
            raise ServiceError(NO_FREE_BUSY_HERE)
        return google.client.busy(emails, start, end)

    def update_task(self, original: Task, new: NewTask) -> Task:
        """Change a Todoist task, `original` being the task as the user opened it (see update_event)."""
        with self._write_lock:
            original = original.model_copy(update={"id": self._real_id(original.id)})
            change = Change(
                kind="update_task",
                key=uuid.uuid4().hex,
                item_id=original.id,
                label=f"Change {_quoted(original.content)}",
                task=original,
                new_task=new,
            )
            self._submit(change)
            return self._find_task(self._real_id(original.id)) or task_preview(new, original.id, original)

    def delete_task(self, task_id: str) -> None:
        """Delete a task with its subtasks."""
        with self._write_lock:
            task_id = self._real_id(task_id)
            task = self._find_task(task_id)
            change = Change(
                kind="delete_task",
                key=uuid.uuid4().hex,
                item_id=task_id,
                label=f"Delete {_quoted(task.content if task else 'task')}",
                task=task,
            )
            self._submit(change)

    # ---- sending a change, now or later ----------------------------------------------------------

    def _submit(self, change: Change, files: list[Path] | None = None) -> bool:
        """Send a change, after those waiting. Without a connection it joins them. True if sent."""
        if github.is_github(change.item_id):
            raise ServiceError(GITHUB_READ_ONLY)
        with self._write_lock:
            if change.service == "todoist":
                self._connected_todoist()
            journal = Journal()
            try:
                self._send_waiting(change.service)
                for old in list(self._new_ids):  # it may be about an item that was just sent
                    change = change.renamed(old, self._real_id(old))
                with journal.active():
                    undo = self._send(change, files)
            except (ServiceUnavailable, AuthRequired) as exc:
                log_kept = journal.kept()
                if isinstance(exc, AuthRequired) and not log_kept:
                    raise
                if files and not log_kept:
                    raise ServiceError(
                        "Attachments need a connection. Remove them to save this event offline."
                    ) from None
                # What may have arrived must be finished, whatever happens.
                self._queue(change.model_copy(update={"log": log_kept}) if log_kept else change)
                return False
            except ServiceError:
                self._reload()  # shows what it is like in the service
                raise
            # Also when there is nothing to take back, or Ctrl+Z would undo the change before this one.
            self._history.add(Entry(change.label, change.service, undo))
            return True

    def _queue(self, change: Change) -> None:
        waiting = self._cache.changes()
        series = change.event.series_id if change.event else None
        if series and any(
            w.event and w.event.series_id == series and w.scope != "one" for w in waiting.values()
        ):
            raise ServiceError(
                "This series has a change waiting to be sent. Change it again once you are back online."
            )
        for place, created in waiting.items():
            if created.kind != "create_event" or created.item_id != change.item_id or created.log:
                continue
            if change.kind == "update_event" and change.new_event and created.new_event:
                # Not sent yet: the event is simply created as it is now.
                if change.new_event.calendar_id != created.new_event.calendar_id:
                    raise ServiceError("Moving a new event to another calendar needs a connection.")
                self._cache.set_change(
                    place,
                    created.model_copy(
                        update={"new_event": _as_created(created.new_event, change.new_event)}
                    ),
                )
            elif change.kind == "delete_event":
                self._cache.set_change(place, None)
            self._history.add(Entry(change.label, change.service, queued=place, previous=created))
            return
        place = self._cache.add_change(change)
        self._history.add(Entry(change.label, change.service, queued=place))

    def _send_queued(self) -> None:
        """Before a refresh: send what waits, if possible."""
        enabled: dict[Service, bool] = {a.id: True for a in self._enabled()}
        enabled["todoist"] = self._config.todoist_enabled and self._todoist() is not None
        for service, on in enabled.items():
            if not on:
                continue
            try:
                with self._write_lock:
                    self._send_waiting(service)
            except (ServiceUnavailable, AuthRequired) as exc:
                log.info("Changes for %s stay in the queue: %s", service, exc)

    def _send_waiting(self, service: Service) -> None:
        """Send the queued changes in order. Raises ServiceUnavailable or AuthRequired, keeping the
        rest; a change that is refused for good is dropped and reported."""
        for place in [p for p, c in self._cache.changes().items() if c.service == service]:
            change = self._cache.changes().get(place)  # read again: ids may have changed
            if change is None:
                continue
            undo: Steps = []
            journal = Journal(change.log, partial(self._keep_log, place, change))
            try:
                with journal.active():
                    undo = self._send(change)
            except (ServiceUnavailable, AuthRequired):
                self._keep_log(place, change, journal.kept())
                raise
            except Exception as exc:
                log.warning("A queued change was refused: %s", change.label, exc_info=True)
                known = isinstance(exc, Conflict | Forbidden)
                reason = str(exc) if known else f"{self._name(service)} did not accept it."
                self._cache.add_problem(f"{change.label} was not saved. {reason}")
                self._reload()
            self._cache.set_change(place, None)
            self._history.sent(place, undo)

    def _keep_log(self, place: int, change: Change, log: list[dict[str, Any]]) -> None:
        kept = self._cache.changes().get(place)
        if kept and kept.log != log:
            self._cache.set_change(place, change.model_copy(update={"log": log}))

    def _send(self, change: Change, files: list[Path] | None = None) -> Steps:
        """Make the change in its service and in the cache. Returns the steps that take it back."""
        return self._send_task(change) if change.service == "todoist" else self._send_event(change, files)

    def _send_event(self, change: Change, files: list[Path] | None) -> Steps:
        account = self.accounts.get(change.service)
        if change.kind == "delete_event":
            undo = account.client.delete(change.item_id, scope=change.scope, notify=change.notify)
            self._replace_cached(change.item_id)
            if change.scope != "one":
                self._reload()
            return undo
        if change.kind == "answer_event" and change.answer:
            calendar = self._cached_calendar(change.item_id.rpartition(":")[0])
            saved = account.client.respond(
                change.item_id, change.answer, scope=change.scope, calendar=calendar
            )
            if change.scope == "one":
                self._replace_cached(change.item_id, events=[saved.event] if saved.event else [])
        elif change.kind == "create_event" and change.new_event:
            saved = self._send_new_event(account, change, change.new_event, files)
        elif change.event and change.new_event:
            new = change.new_event
            calendar = self._cached_calendar(new.calendar_id)
            saved = account.client.update(change.event, new, calendar, change.scope, change.key)
            self._note_moves(saved.undo, back=True)
            if saved.event:
                self._replace_cached(change.item_id, events=[saved.event])
        else:
            raise ValueError(f"Incomplete change {change.kind}")
        if saved.event is None or change.scope != "one" or (change.new_event and change.new_event.recurrence):
            self._reload()  # only Google knows the occurrences of a series
        return saved.undo

    def _send_new_event(
        self, account: Account, change: Change, new: NewEvent, files: list[Path] | None
    ) -> Saved:
        if files and account.drive is None:
            raise ServiceError(NO_ATTACHMENTS)
        attachments = [account.drive.upload(path) for path in files or [] if account.drive]
        saved = account.client.create(new, attachments, self._cached_calendar(new.calendar_id), change.key)
        if saved.event:
            if saved.event.id != change.item_id:  # the service gave it an id of its own
                self._rename({change.item_id: saved.event.id})
            if not new.recurrence:
                self._replace_cached(change.item_id, events=[saved.event])
        return saved

    def _send_task(self, change: Change) -> Steps:
        client = self._connected_todoist()
        if change.kind == "complete_task":
            due = change.task.due if change.task else None
            undo = client.set_completed(change.item_id, change.completed, due)
            with self._lock:
                self._recent_toggles[change.item_id] = change.completed
                self._update_cached(lambda s: merge(s, completed={change.item_id: change.completed}))
            return undo
        if change.kind == "delete_task":
            undo = client.delete_task(change.item_id)
            self._replace_cached(change.item_id)
            self._reload()  # its subtasks are gone too
            return undo
        if change.kind == "create_task" and change.new_task:
            saved = client.create_task(change.new_task, change.key)
            if saved.task:
                self._rename({change.item_id: saved.task.id})
        elif change.task and change.new_task:
            saved = client.update_task(change.task, change.new_task)
        else:
            raise ValueError(f"Incomplete change {change.kind}")
        if saved.task:
            self._replace_cached(change.item_id, tasks=[saved.task])
        else:
            self._reload()
        return saved.undo

    def _note_moves(self, steps: Steps, *, back: bool = False) -> None:
        """Events these steps move (or, with `back`, moved here) have the id of their new calendar."""
        for step in steps:
            if step.action == "move" and step.calendar_id:
                here, there = (
                    f"{step.calendar_id}:{step.item_id}",
                    f"{step.body['calendar_id']}:{step.item_id}",
                )
                self._rename({there: here} if back else {here: there})

    def _rename(self, ids: dict[str, str]) -> None:
        """These items have new ids: in the queue, in what can be undone, and for windows that show them."""
        self._new_ids.update(ids)
        for new in ids.values():
            self._new_ids.pop(new, None)  # moved back to where it once was
        self._history.rename(ids)
        for place, change in self._cache.changes().items():
            renamed = change
            for old, new in ids.items():
                if change.kind not in ("create_task", "create_event") or change.item_id != old:
                    renamed = renamed.renamed(old, new)
            if renamed is not change:
                self._cache.set_change(place, renamed)

    def _real_id(self, task_id: str) -> str:
        while task_id in self._new_ids:
            task_id = self._new_ids[task_id]
        return task_id

    # ---- undo ------------------------------------------------------------------------------------

    def undo(self) -> str | None:
        """Take back the last change. Returns what it was, or None when there is none."""
        with self._write_lock:
            return self._step_back(redo=False)

    def redo(self) -> str | None:
        """Make the last undone change again."""
        with self._write_lock:
            return self._step_back(redo=True)

    def _step_back(self, *, redo: bool) -> str | None:
        entry = self._history.last(redo=redo)
        if entry is None:
            return None
        current = self._cache.changes().get(entry.queued) if entry.queued is not None else None
        if current and current.log:  # it may have arrived: finish it first, then take it back
            place = entry.queued
            with self._needs_connection(entry.service):
                self._send_waiting(entry.service)
            entry = self._history.last(redo=redo)
            if entry is None or entry.sent_from != place:
                raise ServiceError(f"{current.label} was not saved, so there is nothing to undo.")
        if entry.queued is not None:  # not sent yet: only the queue changes
            self._cache.set_change(entry.queued, entry.previous)
            self._history.replace_last(replace(entry, previous=current), redo=redo)
            self._reload()
            return entry.label
        renamed: dict[str, str] = {}
        with self._needs_connection(entry.service):
            self._send_waiting(entry.service)
        entry = self._history.last(redo=redo) or entry  # sending can change the ids in it
        journal = Journal(entry.log)
        try:
            with self._needs_connection(entry.service), journal.active():
                if entry.service == "todoist":
                    client = self._connected_todoist()
                    back, renamed = client.run(entry.steps)
                else:
                    back = self.accounts.get(entry.service).client.run(entry.steps)
                    renamed = _new_event_ids(back)
        except (ServiceUnavailable, AuthRequired):
            self._history.interrupted(journal.kept(), redo=redo)
            raise
        except ServiceError:
            self._history.replace_last(None, redo=redo)  # it can never be undone
            self._reload()
            raise
        self._history.replace_last(Entry(entry.label, entry.service, back) if back else None, redo=redo)
        self._rename(renamed)
        self._note_moves(entry.steps)
        self._reload()
        return entry.label

    @contextmanager
    def _needs_connection(self, service: Service) -> Iterator[None]:
        try:
            yield
        except ServiceUnavailable as exc:
            raise ServiceUnavailable(f"No connection to {self._name(service)}: try again later.") from exc

    def _name(self, service: Service) -> str:
        return _NAMES.get(service) or self.accounts.get(service).label

    def clear_problems(self) -> None:
        self._cache.clear_problems()

    def forget(self, service: Service) -> None:
        """The account is disconnected: nothing of it can be sent or undone any more."""
        with self._write_lock:
            for place, change in self._cache.changes().items():
                if change.service == service:
                    self._cache.set_change(place, None)
            self._history.forget(service)
            self._completed = None

    # ---- the cache ---------------------------------------------------------------------------------

    def _check_can_change(self, event_id: str) -> None:
        """Calendars from iCal links and GitHub are read-only."""
        if github.is_github(event_id):
            raise ServiceError(GITHUB_READ_ONLY)
        if _is_ics(event_id):
            raise ServiceError("Events of a calendar link cannot be changed")

    def _cached_calendar(self, calendar_id: str) -> Calendar | None:
        cached = self._cache.load_snapshot()
        return next((c for c in cached.snapshot.calendars if c.id == calendar_id), None) if cached else None

    def _find_event(self, event_id: str) -> Event | None:
        snapshot = self.cached_snapshot()
        # The recent ones: just saved, before anything was ever loaded.
        every = [*(snapshot.events if snapshot else []), *self._recent_events]
        return next((e for e in every if e.id == event_id), None)

    def _find_task(self, task_id: str) -> Task | None:
        snapshot = self.cached_snapshot()
        every = [*(snapshot.tasks + snapshot.undated if snapshot else []), *self._recent_tasks]
        return next((t for t in every if t.id == task_id), None)

    def _replace_cached(
        self, old_id: str, *, events: list[Event] | None = None, tasks: list[Task] | None = None
    ) -> None:
        """Drop the item `old_id` from the cache (and from a refresh running now), adding its new version."""
        new_events, new_tasks = events or [], tasks or []
        with self._lock:
            kept = {e.id for e in new_events} | {t.id for t in new_tasks}
            gone = {old_id} - kept
            self._recent_removed |= gone
            self._recent_removed -= kept
            self._recent_events[:] = [e for e in self._recent_events if e.id not in {old_id, *kept}]
            self._recent_tasks[:] = [t for t in self._recent_tasks if t.id not in {old_id, *kept}]
            self._recent_events.extend(new_events)
            self._recent_tasks.extend(new_tasks)
            self._update_cached(lambda s: merge(s, events=new_events, tasks=new_tasks, removed=gone))

    def _reload(self) -> None:
        """What changed cannot be worked out here: the next load asks the services."""
        with self._lock:
            self._reload_wanted = True
            cached = self._cache.load_snapshot()
            if cached is not None:
                old = self._clock() - timedelta(minutes=self._config.refresh_minutes)
                self._cache.save_snapshot(
                    cached.snapshot, cached.range_start, cached.range_end, min(old, cached.fetched_at)
                )

    def projects(self) -> list[Project]:
        client = self._connected_todoist()
        return client.projects()

    def labels(self) -> list[str]:
        """The names of the user's Todoist labels."""
        client = self._connected_todoist()
        return client.labels()

    def _update_cached(self, change: Callable[[Snapshot], Snapshot]) -> None:
        with self._lock:
            cached = self._cache.load_snapshot()
            if cached is not None:
                self._cache.save_snapshot(
                    change(cached.snapshot), cached.range_start, cached.range_end, cached.fetched_at
                )

    # ---- connecting ----------------------------------------------------------------------------

    def connect_todoist(self, token: str) -> None:
        token = token.strip()
        if not token:
            raise AuthRequired("Empty Todoist token")
        self._todoist_factory(token).check_token()
        self._secrets.set(TODOIST_TOKEN, token)
        self._todoist_auth.sign_out()

    def sign_in_todoist(self) -> None:
        """In the browser, with Windar's own key. In place of the API token, if there is one."""
        if not self.accounts.app_keys.todoist:
            raise ServiceError("This copy of Windar needs a key of your own to sign in.")
        if not self._todoist_signing_in.acquire(blocking=False):
            raise ServiceError("The Todoist sign-in is already open in your browser")
        try:
            self._todoist_auth.authorize()
        finally:
            self._todoist_signing_in.release()
        self._secrets.delete(TODOIST_TOKEN)

    def disconnect_account(self, account_id: str) -> None:
        self.accounts.remove(account_id)
        self.forget(account_id)
        self._reload()

    def account_statuses(self) -> list[AccountStatus]:
        """The connected calendar accounts, and those after the first that need a new sign-in."""
        accounts = [a for a in self.accounts.all() if a.id != FIRST or a.auth.is_authorized()]
        several = sum(a.service == "google" for a in accounts) > 1
        return [
            AccountStatus(
                id=a.id,
                service=a.service,
                name=self.accounts.first_address() if a.id == FIRST and several else a.name,
                connected=a.auth.is_authorized(),
            )
            for a in accounts
        ]

    def disconnect_todoist(self) -> None:
        self._todoist_auth.sign_out()
        self._secrets.delete(TODOIST_TOKEN)
        self.forget("todoist")

    def todoist_connected(self) -> bool:
        return self._todoist_auth.is_authorized() or self._secrets.get(TODOIST_TOKEN) is not None

    def connect_github(self, token: str) -> None:
        token = token.strip()
        if not token:
            raise AuthRequired("Empty GitHub token")
        client = self._github_factory(token)
        try:
            client.check_token()
        except AuthRequired as exc:
            raise AuthRequired("GitHub did not accept this token") from exc
        finally:
            client.close_connection()
        self._secrets.set(GITHUB_TOKEN, token)
        self._github_auth.sign_out()

    def start_github_sign_in(self) -> str:
        """The code to type on GitHub's page; then finish_github_sign_in. The chosen repositories stay."""
        if not self.accounts.app_keys.github:
            raise ServiceError("This copy of Windar needs a key of your own to sign in.")
        return self._github_auth.start()

    def finish_github_sign_in(self) -> None:
        """Waits for the user. In place of the token, if there is one."""
        self._github_auth.finish()
        self._secrets.delete(GITHUB_TOKEN)

    def disconnect_github(self) -> None:
        """The names of the chosen repositories go too: they can be private."""
        self._github_auth.sign_out()
        self._secrets.delete(GITHUB_TOKEN)
        if self._visibility:
            for key in self._visibility.chosen(github.PREFIX):
                self._visibility.forget(key)

    def github_connected(self) -> bool:
        return self.github_signed_in() or self._secrets.get(GITHUB_TOKEN) is not None

    def github_signed_in(self) -> bool:
        """With Windar's app, not with a token."""
        return self._github_auth.is_authorized()


def _new_event_ids(steps: Steps) -> dict[str, str]:
    """Deleted events that were made again: some services give them a new id."""
    return {
        f"{s.calendar_id}:{s.body['was']}": f"{s.calendar_id}:{s.item_id}"
        for s in steps
        if s.action == "delete" and s.body.get("was", s.item_id) != s.item_id
    }


def _of_account(snapshot: Snapshot | None, account_id: str) -> tuple[list[Calendar], list[Event]]:
    """What a snapshot holds of one account."""
    if snapshot is None:
        return [], []

    def ours(calendar_id: str) -> bool:
        return (
            not (_is_ics(calendar_id) or github.is_github(calendar_id))
            and account_id_of(calendar_id) == account_id
        )

    return (
        [c for c in snapshot.calendars if ours(c.id)],
        [e for e in snapshot.events if ours(e.calendar_id)],
    )


def _is_ics(calendar_id: str) -> bool:
    return calendar_id.startswith(CALENDAR_PREFIX)


def _in_days(event: Event, start: date, end: date) -> bool:
    """For all-day events."""
    return event.start < end and event.end > start


def _add_once(messages: list[str], text: str) -> None:
    if text not in messages:
        messages.append(text)


def _quoted(title: str) -> str:
    return f"“{title}”"


def _as_created(created: NewEvent, edited: NewEvent) -> NewEvent:
    """A new event as edited before it was sent. What the edit left out stays as it was created."""
    kept = {
        name: getattr(created, name)
        for name in ("recurrence", "guests", "meet", "color_id")
        if name not in edited.model_fields_set or (name != "recurrence" and getattr(edited, name) is None)
    }
    return edited.model_copy(update=kept)
