"""The connected calendar accounts: Google (one or more), Microsoft and iCloud."""

import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date, datetime
from pathlib import Path
from typing import Literal, Protocol, cast

from pydantic import BaseModel, ConfigDict, TypeAdapter, ValidationError

from .account_ids import FIRST, account_id_of
from .models import Answer, Calendar, Event, NewEvent, Scope, SeriesInfo
from .services.app_keys import AppKeys
from .services.errors import AuthRequired, ServiceError
from .services.event_api import Busy
from .services.google_auth import GoogleAuth
from .services.google_calendar import CalendarClient, GoogleApi, GoogleCalendarClient, Saved
from .services.google_drive import GoogleDriveClient
from .services.icloud import ICloudApi, ICloudAuth
from .services.microsoft import GraphApi, MicrosoftAuth
from .services.secrets import GOOGLE_REFRESH_TOKEN, SecretStore
from .services.steps import Step, Steps
from .store import read_json, write_json

log = logging.getLogger(__name__)

AccountService = Literal["google", "microsoft", "icloud"]
SERVICE_NAMES: dict[AccountService, str] = {
    "google": "Google Calendar",
    "microsoft": "Outlook",
    "icloud": "iCloud",
}


class AccountAuth(Protocol):
    def is_authorized(self) -> bool: ...
    def invalidate(self) -> None: ...
    def sign_out(self) -> None: ...


BAD_PASSWORD = "Apple did not accept this. Use an app-specific password, not the one of your Apple Account."  # noqa: S105


def google_address(auth: GoogleAuth) -> str:
    """The address of a Google account: the id of its own calendar."""
    api = GoogleApi(auth.access_token)
    try:
        return next((str(c["id"]) for c in api.calendars() if c.get("primary")), "")
    finally:
        api.close()


class CalendarService(Protocol):
    """What CalendarClient can do."""

    def close_connection(self) -> None: ...
    def calendar_list(self) -> list[tuple[Calendar, bool]]: ...
    def events(
        self, calendar_id: str, start: date, end: date, calendar: Calendar | None = None
    ) -> list[Event]: ...
    def search(self, query: str, calendar: Calendar, start: date, end: date, today: date) -> list[Event]: ...
    def busy(self, emails: list[str], start: datetime, end: datetime) -> Busy: ...
    def create(
        self,
        new: NewEvent,
        attachments: list[dict[str, object]] | None = None,
        calendar: Calendar | None = None,
        event_id: str | None = None,
    ) -> Saved: ...
    def update(
        self,
        original: Event,
        new: NewEvent,
        calendar: Calendar | None = None,
        scope: Scope = "one",
        new_id: str | None = None,
    ) -> Saved: ...
    def delete(self, event_id: str, *, scope: Scope = "one", notify: bool = False) -> Steps: ...
    def respond(
        self, event_id: str, answer: Answer, *, scope: Scope = "one", calendar: Calendar | None = None
    ) -> Saved: ...
    def series(self, event_id: str) -> SeriesInfo: ...
    def run(self, steps: Steps) -> Steps: ...


class PrefixedClient:
    """A client whose calendar and event ids start with the id of its account."""

    def __init__(self, prefix: str, client: CalendarService) -> None:
        self._prefix = prefix
        self._client = client

    def close_connection(self) -> None:
        self._client.close_connection()

    def _in(self, item_id: str) -> str:
        return item_id.removeprefix(self._prefix)

    def _calendar_in(self, calendar: Calendar | None) -> Calendar | None:
        return calendar.model_copy(update={"id": self._in(calendar.id)}) if calendar else None

    def _event_in(self, event: Event) -> Event:
        ids = {"id": self._in(event.id), "calendar_id": self._in(event.calendar_id)}
        return event.model_copy(update=ids)

    def _event_out(self, event: Event) -> Event:
        ids = {"id": self._prefix + event.id, "calendar_id": self._prefix + event.calendar_id}
        return event.model_copy(update=ids)

    def _new_in(self, new: NewEvent) -> NewEvent:
        return new.model_copy(update={"calendar_id": self._in(new.calendar_id)})

    def _steps(self, steps: Steps, change: Callable[[str], str]) -> Steps:
        def one(step: Step) -> Step:
            body = step.body
            if step.action == "move":
                body = {**body, "calendar_id": change(str(body["calendar_id"]))}
            return replace(step, calendar_id=change(step.calendar_id), body=body)

        return [one(step) for step in steps]

    def _steps_out(self, steps: Steps) -> Steps:
        return self._steps(steps, lambda calendar_id: self._prefix + calendar_id)

    def _saved_out(self, saved: Saved) -> Saved:
        return Saved(self._event_out(saved.event) if saved.event else None, self._steps_out(saved.undo))

    def calendar_list(self) -> list[tuple[Calendar, bool]]:
        return [
            (c.model_copy(update={"id": self._prefix + c.id}), selected)
            for c, selected in self._client.calendar_list()
        ]

    def events(
        self, calendar_id: str, start: date, end: date, calendar: Calendar | None = None
    ) -> list[Event]:
        found = self._client.events(self._in(calendar_id), start, end, self._calendar_in(calendar))
        return [self._event_out(e) for e in found]

    def search(self, query: str, calendar: Calendar, start: date, end: date, today: date) -> list[Event]:
        inner = calendar.model_copy(update={"id": self._in(calendar.id)})
        return [self._event_out(e) for e in self._client.search(query, inner, start, end, today)]

    def busy(self, emails: list[str], start: datetime, end: datetime) -> Busy:
        return self._client.busy(emails, start, end)

    def create(
        self,
        new: NewEvent,
        attachments: list[dict[str, object]] | None = None,
        calendar: Calendar | None = None,
        event_id: str | None = None,
    ) -> Saved:
        saved = self._client.create(self._new_in(new), attachments, self._calendar_in(calendar), event_id)
        return self._saved_out(saved)

    def update(
        self,
        original: Event,
        new: NewEvent,
        calendar: Calendar | None = None,
        scope: Scope = "one",
        new_id: str | None = None,
    ) -> Saved:
        opened, inner = self._event_in(original), self._calendar_in(calendar)
        return self._saved_out(self._client.update(opened, self._new_in(new), inner, scope, new_id))

    def delete(self, event_id: str, *, scope: Scope = "one", notify: bool = False) -> Steps:
        return self._steps_out(self._client.delete(self._in(event_id), scope=scope, notify=notify))

    def respond(
        self, event_id: str, answer: Answer, *, scope: Scope = "one", calendar: Calendar | None = None
    ) -> Saved:
        inner = self._calendar_in(calendar)
        return self._saved_out(self._client.respond(self._in(event_id), answer, scope=scope, calendar=inner))

    def series(self, event_id: str) -> SeriesInfo:
        return self._client.series(self._in(event_id))

    def run(self, steps: Steps) -> Steps:
        return self._steps_out(self._client.run(self._steps(steps, self._in)))


@dataclass(frozen=True)
class Account:
    id: str
    service: AccountService
    name: str
    """Its address. Empty for the first Google account, until it is known."""
    auth: AccountAuth
    client: CalendarService
    drive: GoogleDriveClient | None = None
    """Where attachments go: Google only."""

    @property
    def prefix(self) -> str:
        return "" if self.id == FIRST else f"{self.id}:"

    @property
    def label(self) -> str:
        """In messages. The first Google account is just "Google Calendar"."""
        name = SERVICE_NAMES[self.service]
        return name if self.id == FIRST or not self.name else f"{name} ({self.name})"


class _Saved(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    service: AccountService
    name: str = ""
    client_id: str = ""
    """Microsoft: the app registration it signed in with, Windar's or the user's own. Not a secret."""


_ACCOUNTS = TypeAdapter(list[_Saved])


class Accounts:
    """Thread-safe. `path`: where the accounts after the first are listed; their sign-ins are in
    Credential Manager. Google key files are beside it."""

    def __init__(
        self,
        first: Account,
        secrets: SecretStore,
        path: Path | None = None,
        app_keys: AppKeys | None = None,
    ) -> None:
        self.app_keys = app_keys or AppKeys()
        self._first = first
        self._secrets = secrets
        self._path = path
        self._lock = threading.RLock()
        self._connecting = threading.Lock()  # one sign-in at a time
        self._first_address = ""
        self._saved = self._read()
        self._more = [self._made(saved) for saved in self._saved]

    def _read(self) -> list[_Saved]:
        if self._path is None:
            return []
        try:
            return _ACCOUNTS.validate_python(read_json(self._path) or [])
        except ValidationError:
            log.warning("Ignoring unreadable %s", self._path)
            return []

    def _made(self, saved: _Saved) -> Account:
        """The account with its connections."""
        key = saved.id
        auth: AccountAuth
        if saved.service == "google":
            auth = google = self._google_auth(key)
            client: CalendarClient = GoogleCalendarClient(google.access_token)
            drive = GoogleDriveClient(google.access_token)
            return Account(key, "google", saved.name, auth, PrefixedClient(f"{key}:", client), drive)
        if saved.service == "microsoft":
            auth = microsoft = MicrosoftAuth(saved.client_id, self._secrets, f"microsoft_token:{key}")
            client = CalendarClient(GraphApi(microsoft.access_token, saved.name))
        else:
            auth = icloud = ICloudAuth(saved.name, self._secrets, f"icloud_password:{key}")
            client = CalendarClient(ICloudApi(icloud))
        return Account(key, saved.service, saved.name, auth, PrefixedClient(f"{key}:", client))

    def _google_auth(self, account_id: str) -> GoogleAuth:
        key = f"{GOOGLE_REFRESH_TOKEN}:{account_id}"
        return GoogleAuth(self.key_file(account_id), self._secrets, key, self.app_keys.google)

    def key_file(self, account_id: str) -> Path:
        """The user's own OAuth client file for a Google account after the first."""
        if self._path is None:
            raise ServiceError("More accounts are not available")
        return self._path.with_name(f"client_secret-{account_id}.json")

    # ---- reading ---------------------------------------------------------------------------------

    def all(self) -> list[Account]:
        with self._lock:
            return [self._first, *self._more]

    def connected(self) -> list[Account]:
        return [a for a in self.all() if a.auth.is_authorized()]

    def get(self, account_id: str) -> Account:
        found = next((a for a in self.all() if a.id == account_id), None)
        if found is None:
            raise ServiceError("This account is no longer connected.")
        return found

    def of(self, calendar_or_event_id: str) -> Account:
        return self.get(account_id_of(calendar_or_event_id))

    def close(self) -> None:
        for account in self.all():
            account.client.close_connection()
            if account.drive:
                account.drive.close_connection()

    # ---- connecting ------------------------------------------------------------------------------

    def new_id(self, service: AccountService) -> str:

        with self._lock:
            used = [int(a.id.rpartition("-")[2]) for a in self._more if a.service == service]
            return f"{service}-{max(used, default=1 if service == 'google' else 0) + 1}"

    def _add(self, saved: _Saved) -> Account:
        """Remember an account whose sign-in is already kept."""
        with self._lock:
            names = [a.name for a in self.all() if a.service == saved.service]
            if saved.service == "google" and self._first.auth.is_authorized():
                names.append(self.first_address())
            if saved.name.lower() in (name.lower() for name in names):
                raise ServiceError(f"{saved.name} is already connected.")
            account = self._made(saved)
            self._saved.append(saved)
            self._more.append(account)
            self._write()
            return account

    def first_address(self) -> str:
        """Of the first Google account. Asks Google once; empty when it cannot be known now."""
        if not self._first_address and isinstance(self._first.auth, GoogleAuth):
            try:
                self._first_address = google_address(self._first.auth)
            except ServiceError:
                log.info("The address of the first Google account is not known now")
        return self._first_address

    def new_key_file(self) -> Path:
        """Where the OAuth client file for the next Google account waits for its sign-in."""
        return self.key_file("new")

    def choose_key_file(self, source: Path) -> None:
        """The OAuth client file for the next Google account."""
        GoogleAuth(self.new_key_file(), self._secrets, "").use_client_file_of(source)

    def connect_google(self, *, one_click: bool = False) -> Account:
        """One more Google account. `one_click`: with Windar's key; else with the key file chosen for it, or
        the first account's."""
        with self._connecting:
            new_id = self.new_id("google")
            auth = self._google_auth(new_id)
            chosen = self.new_key_file()
            first = cast("GoogleAuth", self._first.auth).client_secret_path
            try:
                if not one_click:
                    auth.use_client_file_of(chosen if chosen.is_file() else first)
                auth.authorize(one_click=one_click)
                account = self._add(_Saved(id=new_id, service="google", name=google_address(auth)))
            except Exception:
                auth.sign_out()
                auth.client_secret_path.unlink(missing_ok=True)
                raise
            if not one_click:
                chosen.unlink(missing_ok=True)
            return account

    def connect_microsoft(self, client_id: str = "") -> Account:
        """`client_id`: of the user's own app registration; empty for Windar's."""
        client_id = client_id or self.app_keys.microsoft
        with self._connecting:
            new_id = self.new_id("microsoft")
            auth = MicrosoftAuth(client_id, self._secrets, f"microsoft_token:{new_id}")
            try:
                auth.authorize()
                name = auth.address()
                return self._add(_Saved(id=new_id, service="microsoft", name=name, client_id=client_id))
            except Exception:
                auth.sign_out()
                raise

    def connect_icloud(self, apple_id: str, password: str) -> Account:
        with self._connecting:
            new_id = self.new_id("icloud")
            auth = ICloudAuth(apple_id, self._secrets, f"icloud_password:{new_id}")
            api = ICloudApi(auth)
            try:
                auth.sign_in(password)
                list(api.calendars())  # is the password right?
                return self._add(_Saved(id=new_id, service="icloud", name=apple_id))
            except AuthRequired as exc:
                auth.sign_out()
                raise AuthRequired(BAD_PASSWORD) from exc
            except Exception:
                auth.sign_out()
                raise
            finally:
                api.close()

    def sign_in_again(self, account_id: str) -> None:
        """After its sign-in expired. What waits to be sent stays."""
        auth = self.get(account_id).auth
        if not isinstance(auth, GoogleAuth | MicrosoftAuth):
            raise ServiceError("Disconnect this account and connect it again.")
        with self._connecting:
            auth.authorize()

    def remove(self, account_id: str) -> None:
        """Sign out of an account and forget it. The first one stays, signed out."""
        account = self.get(account_id)
        account.auth.sign_out()
        if account_id == FIRST:
            self._first_address = ""
            return
        with self._lock:
            self._more = [a for a in self._more if a.id != account_id]
            self._saved = [s for s in self._saved if s.id != account_id]
            self._write()
        if account.service == "google":
            self.key_file(account_id).unlink(missing_ok=True)
        account.client.close_connection()

    def _write(self) -> None:
        if self._path is None:
            raise ServiceError("More accounts are not available")
        write_json(self._path, _ACCOUNTS.dump_python(self._saved))


def without_doubles(found: list[tuple[Account, list[tuple[Calendar, bool]]]]) -> set[str]:
    """Ids of the calendars to leave out: a Google calendar shared between two of the user's accounts
    is listed by both. The first account that can change it keeps it, else simply the first."""
    kept: dict[str, Calendar] = {}
    dropped: set[str] = set()
    for account, calendars in found:
        if account.service != "google":
            continue
        for calendar, _ in calendars:
            raw = calendar.id.removeprefix(account.prefix)
            other = kept.setdefault(raw, calendar)
            if other is calendar:
                continue
            if calendar.can_write and not other.can_write:
                kept[raw], calendar = calendar, other  # noqa: PLW2901 (the one to drop)
            dropped.add(calendar.id)
    return dropped
