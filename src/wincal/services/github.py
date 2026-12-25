"""GitHub, read only: the milestones, the releases and the reviews asked of the user, in the repositories
they chose (https://docs.github.com/en/rest).

A repository is a calendar with the id "github:<owner>/<name>", which is also its key in visibility.json.
"""

import logging
import re
import threading
import time
import zlib
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any, ClassVar, Literal

import httpx

from ..models import Calendar, Event, Task
from .browser_auth import SignIn
from .errors import AuthRequired, ServiceError, ServiceUnavailable
from .http import TIMEOUT, json_body, parse_each, send

log = logging.getLogger(__name__)

BASE_URL = "https://api.github.com"
API_VERSION = "2026-03-10"
WEB_PREFIX = "https://github.com/"
PREFIX = "github:"
KIND_PREFIX = "github-kind:"

Kind = Literal["milestones", "reviews", "releases"]
KINDS: dict[Kind, tuple[str, bool]] = {
    "milestones": ("Milestones with a due date", True),
    "reviews": ("Pull requests waiting for your review", True),
    "releases": ("Published releases", False),
}
"""What can be shown: its name and whether it is unless the user says otherwise."""

_LISTS = ("items", "installations", "repositories")
PAGE_SIZE = 100  # the API's maximum
MAX_PAGES = 10
MAX_TEXT = 2000
"""Release notes can be very long: only their beginning is kept."""
COLORS = ("#8250df", "#1a7f37", "#0969da", "#bf3989", "#9a6700", "#bc4c00", "#1b7c83", "#6e7781")
_NAME = re.compile(r"(?!\.+/)[\w.-]+/(?!\.+\Z)[\w.-]+", re.ASCII)


def is_repository(name: str) -> bool:
    """Whether it is "owner/name" and nothing else: it becomes part of an address."""
    return _NAME.fullmatch(name) is not None


def is_github(item_id: str) -> bool:
    """Of a calendar, event or task."""
    return item_id.startswith(PREFIX)


def is_key(key: str) -> bool:
    """Whether it stands for a repository or a kind of item that can be shown."""
    if key.startswith(KIND_PREFIX):
        return key.removeprefix(KIND_PREFIX) in KINDS
    return is_github(key) and is_repository(key.removeprefix(PREFIX))


def color_of(repository: str) -> str:
    """Always the same for a repository."""
    return COLORS[zlib.crc32(repository.encode()) % len(COLORS)]


def calendar_of(repository: str) -> Calendar:
    return Calendar(id=PREFIX + repository, name=repository, color=color_of(repository), can_write=False)


def _all_day(repository: str, item: str, day: date, title: str, *, text: object, link: object) -> Event:
    return Event(
        id=f"{PREFIX}{repository}:{item}",
        calendar_id=PREFIX + repository,
        calendar_name=repository,
        title=title,
        start=day,
        end=day + timedelta(days=1),
        all_day=True,
        description=str(text or "").strip()[:MAX_TEXT] or None,
        link=str(link),
        can_modify=False,
    )


@dataclass
class _Asked:
    """A code the user has been given, to type on GitHub's page."""

    device_code: str
    interval: float
    until: float
    given_up: threading.Event = field(default_factory=threading.Event)


class GitHubAuth(SignIn):
    """Signing in with Windar's own GitHub App: the user types a code on GitHub's page (the "device flow",
    the one without a secret). The app sees only the repositories the user installs it on. The other way is a
    token of the user's."""

    company = "GitHub"
    product = "GitHub"
    token_url = "https://github.com/login/oauth/access_token"  # noqa: S105 (endpoint URL)
    code_url: ClassVar = "https://github.com/login/device/code"

    _asked: _Asked | None = None

    def start(self) -> str:
        """The code to type on GitHub's page. An earlier one is given up."""
        self.give_up()
        # This scope only asks for a sign-in that is renewed, whatever the settings of the app.
        answer = self._post(self.code_url, {"scope": "offline_access"})
        code, device_code = answer.get("user_code"), answer.get("device_code")
        if not isinstance(code, str) or not isinstance(device_code, str):
            raise ServiceError("GitHub gave no code to sign in with")
        until = time.monotonic() + float(answer.get("expires_in", 900))
        self._asked = _Asked(device_code, float(answer.get("interval", 5)), until)
        return code

    def finish(self) -> None:
        """Wait until the user has typed the code (blocking, up to 15 minutes) and keep the sign-in."""
        asked = self._asked
        if asked is None:
            raise self._refused()
        form = {
            "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
            "device_code": asked.device_code,
        }
        while time.monotonic() < asked.until and not asked.given_up.wait(asked.interval):
            try:
                answer = self._post(self.token_url, form)
            except ServiceUnavailable:
                continue  # the code is still good
            error = answer.get("error")
            if error == "slow_down":
                asked.interval = float(answer.get("interval", asked.interval + 5))
            elif error is None:
                with self._lock:
                    if asked.given_up.is_set() or not answer.get("refresh_token"):
                        break
                    self._keep(answer)
                return
            elif error != "authorization_pending":
                log.warning("GitHub sign-in refused: %s", error)
                break
        raise self._refused()

    def sign_out(self) -> None:
        self.give_up()
        super().sign_out()

    def give_up(self) -> None:
        if self._asked:
            self._asked.given_up.set()


class GitHubClient:
    """`token`: one of the user's, or what gives the one of the moment when signed in with Windar's app."""

    def __init__(self, token: str | Callable[[], str], http: httpx.Client | None = None) -> None:
        # Renamed repositories answer with a redirect.
        self._http = http or httpx.Client(timeout=TIMEOUT, follow_redirects=True)
        self._token = token
        self._headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": API_VERSION,
        }

    def close_connection(self) -> None:
        self._http.close()

    def check_token(self) -> None:
        self._get(f"{BASE_URL}/user")

    def repositories(self) -> list[str]:
        """Those the token can see, the ones worked on last first; no forks and nothing archived."""
        if isinstance(self._token, str):
            found = list(self._pages("/user/repos", {"sort": "pushed"}))
        else:
            places = [int(i["id"]) for i in self._pages("/user/installations", {})]
            found = [r for i in places for r in self._pages(f"/user/installations/{i}/repositories", {})]
            found.sort(key=lambda r: str(r.get("pushed_at") or ""), reverse=True)
        return parse_each(
            found, lambda r: None if r["fork"] or r["archived"] else str(r["full_name"]), "repository"
        )

    def milestones(self, repository: str) -> list[Event]:
        """The open ones that have a due date."""

        def parse(raw: dict[str, Any]) -> Event | None:
            if not raw.get("due_on"):
                return None
            # GitHub keeps a day, written as an instant early in it: its UTC date is the one chosen.
            day = datetime.fromisoformat(raw["due_on"]).date()
            item = f"milestone:{raw['number']}"
            return _all_day(
                repository, item, day, raw["title"], text=raw.get("description"), link=raw["html_url"]
            )

        found = self._pages(f"/repos/{_checked(repository)}/milestones", {"state": "open"})
        return parse_each(found, parse, "milestone")

    def releases(self, repository: str) -> list[Event]:
        """The latest ones, up to MAX_PAGES pages."""

        def parse(raw: dict[str, Any]) -> Event | None:
            if raw.get("draft") or not raw.get("published_at"):
                return None
            day = datetime.fromisoformat(raw["published_at"]).astimezone().date()
            title = str(raw.get("name") or raw["tag_name"])
            return _all_day(
                repository, f"release:{raw['id']}", day, title, text=raw.get("body"), link=raw["html_url"]
            )

        return parse_each(self._pages(f"/repos/{_checked(repository)}/releases", {}), parse, "release")

    def reviews(self, repositories: Iterable[str]) -> list[Task]:
        """Open pull requests of these repositories that wait for the user's review, or their team's."""
        chosen = {name.casefold(): name for name in repositories}

        def parse(raw: dict[str, Any]) -> Task | None:
            repository = chosen.get(str(raw["repository_url"]).partition("/repos/")[2].casefold())
            if repository is None:
                return None
            return Task(
                id=f"{PREFIX}{repository}:pull:{raw['number']}",
                content=str(raw["title"]),
                completed=False,
                project_id=PREFIX + repository,
                link=str(raw["html_url"]),
                can_modify=False,
            )

        query = "is:pr is:open archived:false review-requested:@me"
        return parse_each(self._pages("/search/issues", {"q": query}), parse, "pull request")

    def _get(self, url: str, params: dict[str, str | int] | None = None) -> httpx.Response:
        def ask(token: str) -> httpx.Response:
            headers = {**self._headers, "Authorization": f"Bearer {token}"}
            return send(self._http, "GET", url, params=params, headers=headers)

        if isinstance(self._token, str):
            return ask(self._token)
        token = self._token()
        try:
            return ask(token)
        except AuthRequired:
            # Renewing a token ends the one before, also for what is being asked at that moment.
            newer = self._token()
            if newer == token:
                raise
            return ask(newer)

    def _pages(self, path: str, params: dict[str, str | int]) -> Iterator[dict[str, Any]]:
        response = self._get(BASE_URL + path, {**params, "per_page": PAGE_SIZE})
        for page in range(1, MAX_PAGES + 1):
            yield from _items(response)
            following = response.links.get("next", {}).get("url")
            if following is None or page == MAX_PAGES:
                return
            if not following.startswith(f"{BASE_URL}/"):  # the token is for GitHub only
                raise ServiceError("GitHub gave an unexpected address")
            response = self._get(following)


def _checked(repository: str) -> str:
    if not is_repository(repository):
        raise ValueError("Not the name of a repository")
    return repository


def _items(response: httpx.Response) -> list[dict[str, Any]]:
    """A page is a list, or an object with the list in it."""
    if not response.content.lstrip().startswith(b"["):
        body = json_body(response)
        return next((list(body[name]) for name in _LISTS if name in body), [])
    try:
        return list(response.json())
    except ValueError as exc:
        raise ServiceUnavailable("GitHub did not answer with JSON") from exc
