"""GitHub, read only: the milestones, the releases and the reviews asked of the user, in the repositories
they chose (https://docs.github.com/en/rest).

A repository is a calendar with the id "github:<owner>/<name>", which is also its key in visibility.json.
"""

import re
import zlib
from collections.abc import Iterable, Iterator
from datetime import date, datetime, timedelta
from typing import Any, Literal

import httpx

from ..models import Calendar, Event, Task
from .errors import ServiceError, ServiceUnavailable
from .http import TIMEOUT, json_body, parse_each, send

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


class GitHubClient:
    def __init__(self, token: str, http: httpx.Client | None = None) -> None:
        # Renamed repositories answer with a redirect.
        self._http = http or httpx.Client(timeout=TIMEOUT, follow_redirects=True)
        self._headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": API_VERSION,
        }

    def close_connection(self) -> None:
        self._http.close()

    def check_token(self) -> None:
        self._get(f"{BASE_URL}/user")

    def repositories(self) -> list[str]:
        """Those the token can see, the ones worked on last first; no forks and nothing archived."""
        found = self._pages("/user/repos", {"sort": "pushed"})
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
        return send(self._http, "GET", url, params=params, headers=self._headers)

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
    """A page is a list, or for a search an object with the list in it."""
    if not response.content.lstrip().startswith(b"["):
        return list(json_body(response).get("items", []))
    try:
        return list(response.json())
    except ValueError as exc:
        raise ServiceUnavailable("GitHub did not answer with JSON") from exc
