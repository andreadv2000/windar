"""The object exposed to the UI as window.pywebview.api.

pywebview exposes every public method and every public attribute, so all state here is private.
Methods run in pywebview worker threads and return JSON-friendly values; raising rejects the JS promise.
"""

import logging
import re
import uuid
import webbrowser
from collections.abc import Callable, Sequence
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, cast, get_args
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ValidationError

from .config import Language
from .models import EMAIL, Answer, Event, EventTemplate, NewEvent, NewTask, PickedFile, Scope, Task
from .services import github
from .services.errors import Conflict, ServiceError
from .services.google_auth import GoogleAuth
from .services.ics import IcsService
from .services.ics_file import IcsFile, read_ics, write_ics
from .services.meetings import is_meeting
from .services.photo import PhotoReader, preview
from .services.places import PlaceSearch
from .services.weather import City, WeatherService
from .settings import SettingsService
from .store import TemplateStore
from .sync import SyncService

log = logging.getLogger(__name__)

Rect = dict[str, float]
MAX_PICKED = 50
SHOW_KEY_PREFIXES = ("google:", "todoist:project:", "todoist:section:", "ics:")  # and GitHub's: github.is_key
MAX_KEY_LENGTH = 1024
MAX_QUERY = 200
MAX_SHOWN_KEYS = 1000
MAX_WINDOW_SIZE = 10_000
MAX_GUESTS = 200
MAX_BUSY_SPAN = timedelta(days=60)  # Google answers for about three months at most
# A guard only: the widget's range grows as you browse its months; the main window stays under ~14 months.
MAX_LOAD_SPAN = timedelta(days=3660)
GOOGLE_EVENT_PREFIX = "https://www.google.com/calendar/"
# The links in the service guides. The UI only names them, so the page can never open anything else.
HELP_PAGES = {
    "google_personal": "https://console.cloud.google.com/auth/overview/personal?clientType=desktop",
    "google_clients": "https://console.cloud.google.com/auth/clients",
    "google_calendar_api": "https://console.cloud.google.com/apis/library/calendar-json.googleapis.com",
    "google_drive_api": "https://console.cloud.google.com/apis/library/drive.googleapis.com",
    "google_help": "https://support.google.com/cloud/answer/15544987",
    "todoist_token": "https://app.todoist.com/app/settings/integrations/developer",
    "todoist_help": "https://www.todoist.com/help/articles/find-your-api-token-Jpzx9IIlB",
    "github_device": "https://github.com/login/device",
    "github_token": "https://github.com/settings/personal-access-tokens/new",
    "github_help": "https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/"
    "managing-your-personal-access-tokens",
    "outlook_calendar": "https://outlook.live.com/calendar/",
    "outlook_work": "https://outlook.office.com/calendar/",
    "outlook_help": "https://support.microsoft.com/en-US/Outlook/share-your-calendar-in-outlook-com",
    "microsoft_apps": "https://entra.microsoft.com/#view/Microsoft_AAD_RegisteredApps/ApplicationsListBlade",
    "microsoft_azure": "https://azure.microsoft.com/pricing/purchase-options/azure-account",
    "microsoft_help": "https://learn.microsoft.com/entra/identity-platform/quickstart-register-app",
    "apple_account": "https://account.apple.com/",
    "apple_passwords_help": "https://support.apple.com/102654",
    "icloud_calendar": "https://www.icloud.com/calendar/",
    "icloud_help": "https://support.apple.com/guide/icloud/share-a-calendar-mm6b1a9479/icloud",
    "moodle_help": "https://docs.moodle.org/en/Calendar_export",
    "google_calendar_settings": "https://calendar.google.com/calendar/r/settings",
    "ical_help": "https://support.google.com/calendar/answer/37648",
    "claude_keys": "https://platform.claude.com/settings/keys",
    "open_meteo": "https://open-meteo.com/",
    "weather_licence": "https://creativecommons.org/licenses/by/4.0/",
}


def _validate[M: BaseModel](model: type[M], payload: dict[str, Any], what: str) -> M:
    try:
        return model.model_validate(payload)
    except ValidationError as exc:
        log.warning("Rejected %s from UI: %s", what, exc)
        raise ValueError(f"The {what} details are not valid") from exc


def _dumped(items: Sequence[BaseModel]) -> list[dict[str, Any]]:
    return [i.model_dump(mode="json", by_alias=True) for i in items]


def _local_day(value: date | datetime) -> date:
    return value.astimezone().date() if isinstance(value, datetime) else value


def _last_day(event: Event) -> date:
    """The last day it is on; one that ends at midnight is not on the next."""
    end = event.end
    if isinstance(end, datetime):
        return _local_day(max(end - timedelta(microseconds=1), cast("datetime", event.start)))
    return max(end - timedelta(days=1), _local_day(event.start))


def _item_id(value: object) -> str:
    item_id = str(value)
    if not item_id or len(item_id) > MAX_KEY_LENGTH:
        raise ValueError("Invalid item")
    return item_id


def _known_zone(value: object) -> str:
    zone = str(value)
    try:
        ZoneInfo(zone)
    except (ZoneInfoNotFoundError, ValueError, OSError) as exc:
        raise ValueError("Unknown time zone") from exc
    return zone


def _show_keys(keys: list[str]) -> list[str]:
    checked = [str(key) for key in keys]
    if len(checked) > MAX_SHOWN_KEYS or not all(
        len(key) <= MAX_KEY_LENGTH and (key.startswith(SHOW_KEY_PREFIXES) or github.is_key(key))
        for key in checked
    ):
        raise ValueError("Unknown calendar")
    return checked


def _scope(value: object) -> Scope:
    if value not in get_args(Scope):
        raise ValueError("Unknown scope")
    return cast("Scope", value)


class Api:
    def __init__(
        self,
        sync: SyncService,
        google_auth: GoogleAuth,
        set_shape: Callable[[list[Rect]], None] = lambda _rects: None,
        *,
        pick_files: Callable[[], list[Path]] = list,
        pick_client_file: Callable[[], Path | None] = lambda: None,
        pick_photo: Callable[[], Path | None] = lambda: None,
        save_file: Callable[[str], Path | None] = lambda _name: None,
        templates: TemplateStore | None = None,
        places: PlaceSearch | None = None,
        photos: PhotoReader | None = None,
        ics: IcsService | None = None,
        settings: SettingsService | None = None,
        weather: WeatherService | None = None,
        open_folder: Callable[[str], None] = lambda _name: None,
        on_change: Callable[[str | None], None] = lambda _day: None,
        resize: Callable[[float, float], None] | None = None,
        window_control: Callable[[str], None] | None = None,
        open_main: Callable[[date | None], None] = lambda _day: None,
        open_form: Callable[[str, dict[str, Any]], None] = lambda _action, _detail: None,
        open_popup: Callable[[str, dict[str, str], float | None], None] = lambda _kind, _params, _top: None,
        close_window: Callable[[], None] = lambda: None,
        grow_window: Callable[[float], None] = lambda _height: None,
        opened_file: Callable[[], Path | None] = lambda: None,
        place_maximize_button: Callable[[float, float, float, float], None] | None = None,
    ) -> None:
        """`opened_file`: the .ics file Windows asked Windar to open.
        `save_file`: asks where to save a file, given a name for it."""
        self._save_file = save_file
        self._templates = templates
        self._opened_file = opened_file
        self._window_control = window_control
        self._open_main = open_main
        self._open_form = open_form
        self._open_popup = open_popup
        self._close_window = close_window
        self._grow_window = grow_window
        self._place_maximize_button = place_maximize_button
        self._resize = resize
        self._pick_client_file = pick_client_file
        self._ics = ics
        self._settings = settings
        self._weather = weather
        self._open_folder = open_folder
        self._on_change = on_change  # tells the widget to reload, optionally showing a day
        self._sync = sync
        self._google_auth = google_auth
        self._set_shape = set_shape
        self._pick_files = pick_files
        self._places = places
        self._pick_photo = pick_photo
        self._photos = photos
        self._photo: tuple[str, Path] | None = None  # id and file of the last photo chosen
        self._ics_file: tuple[str, IcsFile] | None = None  # id and contents of the last .ics file opened
        self._picked: dict[str, Path] = {}  # attachment id -> file chosen in the file dialog

    def load(self, start: str, end: str, force: bool = False) -> dict[str, Any]:
        first, last = date.fromisoformat(start), date.fromisoformat(end)
        if not timedelta(0) < last - first <= MAX_LOAD_SPAN:
            raise ValueError("Invalid date range")
        snapshot = self._sync.load(first, last, force=force)
        return snapshot.model_dump(mode="json", by_alias=True)

    def set_task_completed(self, task_id: str, completed: bool) -> dict[str, bool]:
        try:
            sent = self._sync.set_task_completed(str(task_id), bool(completed))
        except Conflict:
            self._on_change(None)  # show the version from elsewhere
            raise
        self._on_change(None)
        return {"queued": not sent}

    def create_event(self, payload: dict[str, Any]) -> dict[str, Any]:
        new = _validate(NewEvent, payload, "event")
        try:
            files = [self._picked[i] for i in new.attachment_ids]
        except KeyError as exc:
            raise ValueError("An attachment is no longer available: add it again") from exc
        event = self._sync.create_event(new, files)
        for i in new.attachment_ids:
            self._picked.pop(i, None)
        self._on_change(new.start.isoformat()[:10])
        return event.model_dump(mode="json", by_alias=True)

    def create_task(self, payload: dict[str, Any]) -> dict[str, Any]:
        new = _validate(NewTask, payload, "task")
        task = self._sync.create_task(new)
        self._on_change(new.due.isoformat() if new.due else None)
        return task.model_dump(mode="json", by_alias=True)

    def update_event(
        self, original: dict[str, Any], payload: dict[str, Any], scope: str = "one"
    ) -> dict[str, Any]:
        """Change an event, `original` being the event as the form was opened on it. `scope`: of a
        series, "one" occurrence, this and the "following", or "all".
        New attachments are not taken here: the event keeps the ones it has."""
        opened = _validate(Event, original, "event")
        new = _validate(NewEvent, {**payload, "attachmentIds": []}, "event")
        try:
            event = self._sync.update_event(opened, new, _scope(scope))
        except Conflict:
            self._on_change(None)  # show the version from elsewhere
            raise
        self._on_change(new.start.isoformat()[:10])
        return event.model_dump(mode="json", by_alias=True)

    def delete_event(self, event_id: str, scope: str = "one", notify: bool = False) -> None:
        """`notify`: Google emails the guests that it is cancelled."""
        self._sync.delete_event(_item_id(event_id), scope=_scope(scope), notify=bool(notify))
        self._on_change(None)

    def answer_event(self, event_id: str, answer: str, scope: str = "one") -> None:
        """Answer an invitation: "accepted", "tentative" or "declined"."""
        if answer not in get_args(Answer):
            raise ValueError("Unknown answer")
        self._sync.answer_event(_item_id(event_id), cast("Answer", answer), _scope(scope))
        self._on_change(None)

    def event_series(self, event_id: str) -> dict[str, Any]:
        """How the series of an event repeats."""
        return self._sync.event_series(_item_id(event_id)).model_dump(mode="json", by_alias=True)

    def update_task(self, original: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
        """Change a task, `original` being the task as the form was opened on it."""
        opened = _validate(Task, original, "task")
        new = _validate(NewTask, payload, "task")
        try:
            task = self._sync.update_task(opened, new)
        except Conflict:
            self._on_change(None)
            raise
        self._on_change(new.due.isoformat() if new.due else None)
        return task.model_dump(mode="json", by_alias=True)

    def delete_task(self, task_id: str) -> None:
        self._sync.delete_task(_item_id(task_id))
        self._on_change(None)

    def undo(self) -> str | None:
        """Take back the last change. Returns what it was, or None when there is nothing to undo."""
        return self._step(self._sync.undo)

    def redo(self) -> str | None:
        return self._step(self._sync.redo)

    def _step(self, take: Callable[[], str | None]) -> str | None:
        try:
            return take()
        finally:
            self._on_change(None)

    def clear_problems(self) -> None:
        """The user has read which offline changes were not saved."""
        self._sync.clear_problems()
        self._on_change(None)

    def search(self, query: str) -> dict[str, Any]:
        """Events and tasks of any time with these words, from the services themselves."""
        return self._sync.search(str(query)[:MAX_QUERY]).model_dump(mode="json", by_alias=True)

    def todoist_labels(self) -> list[str]:
        return self._sync.labels()

    def todoist_projects(self) -> list[dict[str, Any]]:
        return [p.model_dump(mode="json", by_alias=True) for p in self._sync.projects()]

    def search_places(self, query: str) -> list[dict[str, Any]]:
        if self._places is None:
            return []
        return [p.model_dump(mode="json", by_alias=True) for p in self._places.search(str(query)[:200])]

    def _weather_service(self) -> WeatherService:
        if self._weather is None:
            raise ServiceError("The weather is not available")
        return self._weather

    def weather(self, time_zone: str, retry: bool = False) -> dict[str, Any]:
        """The chosen city and its forecast, in the days of `time_zone`. `retry`: ask at once."""
        zone = _known_zone(time_zone)
        report = self._weather_service().report(zone, retry=bool(retry))
        return report.model_dump(mode="json", by_alias=True)

    def search_cities(self, query: str, language: str = "en") -> list[dict[str, Any]]:
        if language not in get_args(Language):
            raise ValueError("Unknown language")
        return _dumped(self._weather_service().search_cities(str(query)[:MAX_QUERY], language))

    def set_weather_city(self, city: dict[str, Any] | None) -> None:
        """One of those found, or None for no weather."""
        self._weather_service().set_city(None if city is None else _validate(City, city, "city"))

    def pick_attachments(self) -> list[dict[str, Any]]:
        """Open the Windows file dialog. The UI gets ids, names and sizes, never paths."""
        picked: list[dict[str, Any]] = []
        for path in self._pick_files():
            if len(self._picked) >= MAX_PICKED or not path.is_file():
                continue
            file_id = uuid.uuid4().hex
            self._picked[file_id] = path
            picked.append(
                PickedFile(id=file_id, name=path.name, size=path.stat().st_size).model_dump(by_alias=True)
            )
        return picked

    def _photo_reader(self) -> PhotoReader:
        if self._photos is None:
            raise ServiceError("Reading photos is not available")
        return self._photos

    def photo_status(self) -> dict[str, bool]:
        return {"connected": self._photos is not None and self._photos.connected()}

    def connect_claude(self, api_key: str) -> None:
        self._photo_reader().connect(str(api_key))

    def disconnect_claude(self) -> None:
        self._photo_reader().disconnect()

    def pick_photo(self) -> dict[str, str] | None:
        """File dialog for a photo to read. The UI gets an id and a small preview, never the path."""
        path = self._pick_photo()
        if path is None:
            return None
        photo_id = uuid.uuid4().hex
        small = preview(path)
        self._photo = (photo_id, path)
        return {"id": photo_id, "preview": small}

    def read_photo(self, photo_id: str) -> dict[str, Any]:
        """Send the chosen photo to Claude: what to fill in the new item form with. Creates nothing."""
        if self._photo is None or self._photo[0] != str(photo_id):
            raise ValueError("Choose the photo again")
        reading = self._photo_reader().read(self._photo[1], datetime.now().astimezone())
        return reading.model_dump(mode="json", by_alias=True)

    def read_calendar_file(self, time_zone: str) -> dict[str, Any] | None:
        """What is in the .ics file that Windar was asked to open. None = there is none."""
        path = self._opened_file()
        if path is None:
            return None
        self._ics_file = (uuid.uuid4().hex, read_ics(path, _known_zone(time_zone)))
        return {"id": self._ics_file[0], **self._ics_file[1].model_dump(mode="json", by_alias=True)}

    def import_events(self, file_id: str, calendar_id: str, chosen: list[int]) -> dict[str, Any]:
        """Add these events of the file (their places in it) to a calendar. Says how many were added, and
        why it stopped if it could not add them all."""
        if self._ics_file is None or self._ics_file[0] != str(file_id):
            raise ValueError("Open the file again")
        events = self._ics_file[1].events
        places = sorted({int(i) for i in chosen})
        if not places or places[0] < 0 or places[-1] >= len(events):
            raise ValueError("Choose at least one event")
        added, problem = [], None
        for place in places:
            new = events[place].model_copy(update={"calendar_id": str(calendar_id)})
            try:
                self._sync.create_event(new)
            except ServiceError as exc:
                log.warning("Importing an event failed", exc_info=True)
                problem = str(exc)
                break
            added.append(place)
        if added:
            self._on_change(None)
        return {"added": added, "problem": problem}

    def export_events(
        self, start: str, end: str, calendar_ids: list[str], name: str = "Windar"
    ) -> int | None:
        """Save the events of these calendars in [start, end) as an .ics file, where the user chooses.
        Returns how many, or None if they changed their mind."""
        first, last = date.fromisoformat(start), date.fromisoformat(end)
        if not timedelta(0) < last - first <= MAX_LOAD_SPAN:
            raise ValueError("Invalid date range")
        wanted = {str(i) for i in calendar_ids}
        events = [e for e in self._sync.load(first, last).events if e.calendar_id in wanted]
        inside = [e for e in events if _local_day(e.start) < last and _last_day(e) >= first]
        return self._save_events(inside, str(name))

    def export_event(self, event: dict[str, Any]) -> bool:
        """Save one event as an .ics file."""
        chosen = _validate(Event, event, "event")
        return self._save_events([chosen], chosen.title) is not None

    def _save_events(self, events: list[Event], name: str) -> int | None:
        if not events:
            raise ServiceError("There are no events to export in these days.")
        safe = re.sub(r'[<>:"/\\|?*\x00-\x1f\s]+', " ", name).strip(" .")[:80] or "Windar"
        path = self._save_file(f"{safe}.ics")
        if path is None:
            return None
        try:
            path.write_bytes(write_ics(events, datetime.now().astimezone()))
        except OSError as exc:
            raise ServiceError(f"{path.name} could not be saved") from exc
        return len(events)

    def busy_times(self, emails: list[str], start: str, end: str) -> dict[str, list[list[str]] | None]:
        """When these people are busy. None: they do not share it."""
        since, until = datetime.fromisoformat(start), datetime.fromisoformat(end)
        if since.tzinfo is None or until.tzinfo is None or not timedelta(0) < until - since <= MAX_BUSY_SPAN:
            raise ValueError("Invalid date range")
        asked = [str(e) for e in emails]
        if len(asked) > MAX_GUESTS or not all(re.match(EMAIL, e) for e in asked):
            raise ValueError("Invalid email address")
        found = self._sync.busy(asked, since, until)
        return {
            email: None if spans is None else [[a.isoformat(), b.isoformat()] for a, b in spans]
            for email, spans in found.items()
        }

    def _template_store(self) -> TemplateStore:
        if self._templates is None:
            raise ServiceError("Templates are not available")
        return self._templates

    def templates(self) -> list[dict[str, Any]]:
        return _dumped(self._template_store().all())

    def save_template(self, template: dict[str, Any]) -> list[dict[str, Any]]:
        """Add a template, or replace the one with its name. Returns all of them."""
        return _dumped(self._template_store().save(_validate(EventTemplate, template, "template")))

    def delete_template(self, template_id: str) -> list[dict[str, Any]]:
        return _dumped(self._template_store().delete(str(template_id)))

    def connect_google(self, another: bool = False, one_click: bool = False) -> dict[str, bool]:
        """Opens the browser for Google consent. Blocks this worker thread until done.
        `another`: one more account, beside those already connected. `one_click`: with Windar's key, not
        with one of the user's own."""
        if another:
            self._sync.accounts.connect_google(one_click=bool(one_click))
            self._on_change(None)
            return {"ok": True}
        if not one_click and not self._google_auth.is_configured():
            raise ServiceError(f"Put the OAuth client file at {self._google_auth.client_secret_path}")
        self._google_auth.authorize(one_click=bool(one_click))
        self._on_change(None)
        return {"ok": True}

    def connect_microsoft(self, client_id: str = "") -> dict[str, bool]:
        """An Outlook or Microsoft 365 account: opens the browser. `client_id`: of the user's own app;
        empty for Windar's."""
        self._sync.accounts.connect_microsoft(str(client_id).strip())
        self._on_change(None)
        return {"ok": True}

    def connect_icloud(self, apple_id: str, password: str) -> dict[str, bool]:
        """`password`: an app-specific one."""
        name, secret = str(apple_id).strip(), str(password).strip()
        if not re.fullmatch(EMAIL, name) or not secret:
            raise ValueError("Give your Apple Account address and an app-specific password")
        self._sync.accounts.connect_icloud(name, secret)
        self._on_change(None)
        return {"ok": True}

    def sign_in_again(self, account_id: str) -> dict[str, bool]:
        self._sync.accounts.sign_in_again(str(account_id))
        self._on_change(None)
        return {"ok": True}

    def disconnect_account(self, account_id: str) -> None:
        self._sync.disconnect_account(str(account_id))
        self._on_change(None)

    def connect_todoist(self, token: str = "") -> dict[str, bool]:
        """`token`: the user's API token. Empty: opens the browser to sign in with Windar's key."""
        if str(token).strip():
            self._sync.connect_todoist(str(token))
        else:
            self._sync.sign_in_todoist()
        self._on_change(None)
        return {"ok": True}

    def connect_github(self, token: str) -> dict[str, bool]:
        """Also to replace a token that has ended: the chosen repositories stay."""
        self._sync.connect_github(str(token))
        self._on_change(None)
        return {"ok": True}

    def start_github_sign_in(self) -> dict[str, str]:
        """The code to type on GitHub's page ("github_device"). finish_github_sign_in waits for that."""
        return {"code": self._sync.start_github_sign_in()}

    def finish_github_sign_in(self) -> dict[str, bool]:
        self._sync.finish_github_sign_in()
        self._on_change(None)
        return {"ok": True}

    def choose_github_repositories(self) -> None:
        """Open GitHub's page to choose what Windar's app can see."""
        app = self._sync.accounts.app_keys.github_app
        if not app:
            raise ServiceError("This copy of Windar needs a key of your own to sign in.")
        webbrowser.open(f"{github.WEB_PREFIX}apps/{app}/installations/new")

    def disconnect_github(self) -> None:
        self._sync.disconnect_github()
        self._on_change(None)

    def github_repositories(self) -> list[dict[str, Any]]:
        """Every repository to choose from, and whether each is shown."""
        return _dumped(self._sync.github_repositories())

    def show_options(self) -> dict[str, Any]:
        """Per connected service: its calendars or projects (with sections) and whether each is shown."""
        options = self._sync.show_options()
        return {
            name: None if items is None else [o.model_dump(mode="json", by_alias=True) for o in items]
            for name, items in options.items()
        }

    def set_shown(self, key: str, shown: bool) -> None:
        """Show or hide a calendar, project or section in the widget."""
        self.set_all_shown([key], shown)

    def set_all_shown(self, keys: list[str], shown: bool) -> None:
        """Show or hide several at once (all of a service), with a single reload."""
        for key in _show_keys(keys):
            self._sync.set_shown(key, bool(shown))
        self._on_change(None)

    def forget_shown(self, keys: list[str]) -> None:
        """Back to how they were before any choice: a GitHub repository is no longer one of the chosen."""
        for key in _show_keys(keys):
            self._sync.forget_shown(key)
        self._on_change(None)

    def _settings_service(self) -> SettingsService:
        if self._settings is None:
            raise ServiceError("Settings are not available")
        return self._settings

    def settings(self) -> dict[str, Any]:
        return self._settings_service().current()

    def change_settings(self, changes: dict[str, Any]) -> dict[str, Any]:
        """Save some of the settings and use them at once. Returns all of them."""
        return self._settings_service().change(changes)

    def open_folder(self, name: str) -> None:
        """Show the "settings" or "logs" folder in Explorer."""
        if name not in {"settings", "logs"}:
            raise ValueError("Unknown folder")
        self._open_folder(name)

    def connection_status(self) -> dict[str, Any]:
        """`oneClick`: Windar has a key of its own for that service."""
        keys = self._sync.accounts.app_keys
        return {
            "google": {
                "configured": self._google_auth.is_configured(),
                "connected": self._google_auth.is_authorized(),
                "oneClick": keys.google is not None,
            },
            "microsoft": {"oneClick": bool(keys.microsoft)},
            "todoist": {"connected": self._sync.todoist_connected(), "oneClick": bool(keys.todoist)},
            "github": {
                "connected": self._sync.github_connected(),
                "oneClick": bool(keys.github),
                "signedIn": self._sync.github_signed_in(),
            },
            "links": [f.model_dump(by_alias=True) for f in self._ics.feeds()] if self._ics else [],
            "accounts": _dumped(self._sync.account_statuses()),
        }

    def choose_google_client_file(self, another: bool = False) -> dict[str, bool]:
        """File dialog for the client_secret JSON from Google Cloud. {"chosen": False} if cancelled.
        `another`: for one more account."""
        path = self._pick_client_file()
        if path is None:
            return {"chosen": False}
        if another:
            self._sync.accounts.choose_key_file(path)
            return {"chosen": True}
        self._google_auth.install_client_file(path)
        self._on_change(None)
        return {"chosen": True}

    def disconnect_todoist(self) -> None:
        self._sync.disconnect_todoist()
        self._on_change(None)

    def add_calendar_link(self, name: str, url: str, color: str, service: str = "link") -> dict[str, Any]:
        """`service`: whose guide the link came from ("outlook", "icloud", "moodle" or just "link")."""
        if self._ics is None:
            raise ServiceError("Calendar links are not available")
        try:
            feed = self._ics.add(str(name), str(url), str(color), str(service))
        except ValidationError as exc:
            raise ValueError("Give the calendar a name and a color") from exc
        self._on_change(None)
        return feed.model_dump(by_alias=True)

    def remove_calendar_link(self, feed_id: str) -> None:
        if self._ics is not None:
            self._ics.remove(str(feed_id))
            self._on_change(None)

    def open_main_window(self, day: str | None = None) -> None:
        """From the widget or a popup: bring up the main Windar window, on `day` (YYYY-MM-DD) if given."""
        self._open_main(date.fromisoformat(str(day)) if day else None)

    def open_form(self, action: str, day: str | None = None, task_id: str | None = None) -> None:
        """From the widget: bring up the main window with the form for a new event or task on `day`
        (YYYY-MM-DD; a task without one has no date), or for changing a task."""
        action = str(action)
        detail: dict[str, Any]
        if action == "edit-task":
            item_id = str(task_id or "")
            if not item_id or len(item_id) > MAX_KEY_LENGTH:
                raise ValueError("Invalid item")
            detail = {"id": item_id}
        elif action not in {"new-event", "new-task"}:
            raise ValueError(f"Unknown form {action!r}")
        elif day or action == "new-event":
            detail = {"day": date.fromisoformat(str(day)).isoformat()}
        else:
            detail = {"undated": True}
        self._open_form(action, detail)

    def open_details(self, kind: str, item_id: str, day: str, top: float) -> None:
        """From the widget: a floating window with an event's or task's details, beside the widget at
        `top` logical pixels below its top."""
        if kind not in {"event", "task"}:
            raise ValueError(f"Unknown item kind {kind!r}")
        item_id = str(item_id)
        if not item_id or len(item_id) > MAX_KEY_LENGTH:
            raise ValueError("Invalid item")
        offset = float(top)
        if not 0 <= offset < MAX_WINDOW_SIZE:
            raise ValueError("Invalid position")
        params = {"kind": kind, "id": item_id, "day": date.fromisoformat(str(day)).isoformat()}
        self._open_popup("details", params, offset)

    def close_window(self) -> None:
        """Close the floating window this page is in (popups only)."""
        self._close_window()

    def grow_window(self, height: float) -> None:
        """Make the floating window this page is in taller, in logical pixels (popups only)."""
        h = float(height)
        if not 0 < h < MAX_WINDOW_SIZE:
            raise ValueError("Invalid size")
        self._grow_window(h)

    def resize_widget(self, width: float, height: float) -> None:
        """From the corner grip: the widget window's new size in logical pixels (widget only)."""
        if self._resize is None:
            return
        w, h = float(width), float(height)
        if not (0 < w < MAX_WINDOW_SIZE and 0 < h < MAX_WINDOW_SIZE):
            raise ValueError("Invalid size")
        self._resize(w, h)

    def window_control(self, action: str) -> None:
        """Main window only: "minimize", "maximize" (toggles) or "close" (hides)."""
        if self._window_control is None:
            raise ValueError("Not available in this window")
        self._window_control(str(action))

    def place_maximize_button(self, left: float, top: float, right: float, bottom: float) -> None:
        """Main window only: where the page draws the button, in logical pixels of the page."""
        if self._place_maximize_button is None:
            raise ValueError("Not available in this window")
        box = float(left), float(top), float(right), float(bottom)
        if not all(0 <= side < MAX_WINDOW_SIZE for side in box):
            raise ValueError("Invalid position")
        self._place_maximize_button(*box)

    def open_link(self, url: str) -> None:
        """Open an event in Google Calendar's web app or an item on GitHub, or join a meeting of a known
        service; any other address is refused."""
        url = str(url)
        known = url.startswith((GOOGLE_EVENT_PREFIX, github.WEB_PREFIX)) and len(url) <= MAX_KEY_LENGTH
        if not known and not is_meeting(url):
            raise ValueError("Only Google Calendar, GitHub and meeting links can be opened")
        webbrowser.open(url)

    def open_help(self, topic: str) -> None:
        """Open one of the fixed pages of the service guides in the default browser."""
        url = HELP_PAGES.get(str(topic))
        if url is None:
            raise ValueError(f"Unknown help topic {topic!r}")
        webbrowser.open(url)

    def set_shape(self, rects: list[Rect]) -> None:
        """Rounded rectangles {x, y, w, h, r} in physical pixels; clicks outside them reach the desktop."""
        self._set_shape([{k: float(r[k]) for k in ("x", "y", "w", "h", "r")} for r in rects])
