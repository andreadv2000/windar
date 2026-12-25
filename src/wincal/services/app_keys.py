"""Windar's own registrations with Google, Microsoft, Todoist and GitHub, for signing in with one click.

They say which app is asking, not who the user is. They are in `app_keys.json` beside the package, a file
git ignores and scripts/build.ps1 bundles. Without it Windar works with the user's own keys only. A desktop
app cannot keep Google's "secret" from who looks for it, and Google does not expect it to: leaving it out of
the repository only makes abuse harder."""

import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, ValidationError

log = logging.getLogger(__name__)

APP_KEYS_FILE = Path(__file__).resolve().parents[1] / "app_keys.json"  # also in the bundle (windar.spec)
_GOOGLE_ID = re.compile(r"[\w-]+\.apps\.googleusercontent\.com", re.ASCII)
MICROSOFT_ID = re.compile(r"[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}")
_TODOIST_ID = re.compile(r"tdd_[0-9a-f]{32}")
_GITHUB_ID = re.compile(r"Iv[\w.]{10,40}", re.ASCII)
_GITHUB_APP = re.compile(r"[a-z0-9][a-z0-9-]*")


class _Google(BaseModel):
    model_config = ConfigDict(extra="forbid")

    client_id: str
    client_secret: str


class _GitHub(BaseModel):
    model_config = ConfigDict(extra="forbid")

    client_id: str
    """Not the app ID, which is a number."""
    app: str
    """Its name in the address of its page: github.com/apps/<app>."""


class _File(BaseModel):
    model_config = ConfigDict(extra="forbid")

    google: _Google | None = None
    microsoft: str = ""
    """The application (client) ID."""
    todoist: str = ""
    """The client ID of a public client: it has no secret."""
    github: _GitHub | None = None
    test: bool = False
    """The keys of the test registrations: not for a public build."""


@dataclass(frozen=True)
class AppKeys:
    google: dict[str, Any] | None = field(default=None, repr=False)
    """As the "installed" part of the file Google Cloud gives."""
    microsoft: str = ""
    todoist: str = ""
    github: str = ""
    github_app: str = ""
    test: bool = False


def read_app_keys(path: Path = APP_KEYS_FILE) -> AppKeys:
    """Raises OSError or ValueError, whose text never quotes the keys."""
    try:
        raw = _File.model_validate_json(path.read_bytes())
    except ValidationError as exc:
        wrong = ", ".join(".".join(map(str, e["loc"])) or "not JSON" for e in exc.errors())
        raise ValueError(f"{path.name} is not valid: {wrong}") from None
    if raw.google and not (_GOOGLE_ID.fullmatch(raw.google.client_id) and raw.google.client_secret):
        raise ValueError(f"{path.name} is not valid: google")
    if raw.microsoft and not MICROSOFT_ID.fullmatch(raw.microsoft):
        raise ValueError(f"{path.name} is not valid: microsoft")
    if raw.todoist and not _TODOIST_ID.fullmatch(raw.todoist):
        raise ValueError(f"{path.name} is not valid: todoist")
    if raw.github and not (
        _GITHUB_ID.fullmatch(raw.github.client_id) and _GITHUB_APP.fullmatch(raw.github.app)
    ):
        raise ValueError(f"{path.name} is not valid: github")
    google = None
    if raw.google:
        google = {
            **raw.google.model_dump(),
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
        }
    return AppKeys(
        google,
        raw.microsoft,
        raw.todoist,
        raw.github.client_id if raw.github else "",
        raw.github.app if raw.github else "",
        raw.test,
    )


def load_app_keys(path: Path = APP_KEYS_FILE) -> AppKeys:
    """No keys when there is no usable file: signing in then takes a key of the user's own."""
    try:
        return read_app_keys(path)
    except FileNotFoundError:
        return AppKeys()
    except (OSError, ValueError) as exc:
        log.warning("Ignoring Windar's keys: %s", exc)
        return AppKeys()
