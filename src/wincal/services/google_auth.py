"""Google OAuth 2.0 for an installed app: one browser sign-in, then a refresh token in Credential Manager."""

import json
import logging
import threading
from pathlib import Path
from typing import Any

import google.auth.exceptions
import requests
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

from .errors import AuthRequired, NotSent, ServiceError, ServiceUnavailable
from .secrets import GOOGLE_REFRESH_TOKEN, SecretStore

log = logging.getLogger(__name__)

SCOPES = [
    "https://www.googleapis.com/auth/calendar.events",  # read and create events
    "https://www.googleapis.com/auth/calendar.calendarlist.readonly",  # list calendars and colors
    "https://www.googleapis.com/auth/drive.file",  # upload event attachments (only files it creates)
    "https://www.googleapis.com/auth/calendar.freebusy",  # when the guests of an event are busy
]
TOKEN_URI = "https://oauth2.googleapis.com/token"  # noqa: S105 (endpoint URL)
SIGN_IN_TIMEOUT_S = 300


class GoogleAuth:
    def __init__(
        self, client_secret_path: Path, secrets: SecretStore, key: str = GOOGLE_REFRESH_TOKEN
    ) -> None:
        """`key`: where the sign-in is kept; every account has its own."""
        self._key = key
        self._client_secret_path = client_secret_path
        self._secrets = secrets
        self._credentials: Credentials | None = None
        self._lock = threading.Lock()
        self._flow_lock = threading.Lock()  # one browser sign-in at a time

    @property
    def client_secret_path(self) -> Path:
        return self._client_secret_path

    def is_configured(self) -> bool:
        """The OAuth client file from Google Cloud Console is in place."""
        return self._client_secret_path.is_file()

    def install_client_file(self, source: Path) -> None:
        """Copy the OAuth client file downloaded from Google Cloud Console into place.
        Raises AuthRequired if it is not a Desktop app client. Signs out: a new client needs consent."""
        _client_info(source)
        self._client_secret_path.write_bytes(source.read_bytes())
        self.sign_out()

    def use_client_file_of(self, other: Path) -> None:
        """Sign in with a copy of another account's OAuth client."""
        _client_info(other)
        self._client_secret_path.write_bytes(other.read_bytes())

    def is_authorized(self) -> bool:
        return self._secrets.get(self._key) is not None

    def authorize(self) -> None:
        """Open the browser for consent (blocking, up to 5 minutes) and store the refresh token.

        Raises AuthRequired (bad client file, consent denied or timed out), ServiceUnavailable (network)
        or ServiceError (a sign-in is already open)."""
        if not self._flow_lock.acquire(blocking=False):
            raise ServiceError("Google sign-in is already open in the browser")
        try:
            credentials = self._run_flow()
        finally:
            self._flow_lock.release()
        if not credentials.refresh_token:
            raise AuthRequired("Google did not return a refresh token; remove the app's access and retry")
        with self._lock:
            self._secrets.set(self._key, credentials.refresh_token)
            self._credentials = credentials

    def _run_flow(self) -> Credentials:
        _client_info(self._client_secret_path)  # readable errors for a missing or wrong file
        try:
            flow = InstalledAppFlow.from_client_secrets_file(str(self._client_secret_path), SCOPES)
            credentials = flow.run_local_server(
                host="localhost",
                port=0,
                open_browser=True,
                timeout_seconds=SIGN_IN_TIMEOUT_S,
                authorization_prompt_message="",
                success_message="Windar is connected to Google Calendar. You can close this tab.",
                prompt="consent",  # Google returns a refresh token only with explicit consent
            )
        except requests.RequestException as exc:
            raise ServiceUnavailable("Cannot reach Google to finish the sign-in") from exc
        except Exception as exc:
            log.warning("Google sign-in did not complete: %r", exc)
            raise AuthRequired("Google sign-in was not completed") from exc
        if not isinstance(credentials, Credentials):
            raise AuthRequired("Google sign-in returned no credentials")
        return credentials

    def invalidate(self) -> None:
        """Forget the cached access token (e.g. after a 401), keeping the refresh token."""
        with self._lock:
            self._credentials = None

    def sign_out(self) -> None:
        with self._lock:
            self._secrets.delete(self._key)
            self._credentials = None

    def access_token(self) -> str:
        """A valid access token, refreshed when needed. Raises AuthRequired or ServiceUnavailable."""
        with self._lock:
            credentials = self._credentials or self._load()
            if not credentials.valid:
                try:
                    credentials.refresh(Request())  # type: ignore[no-untyped-call]
                except google.auth.exceptions.RefreshError as exc:
                    if getattr(exc, "retryable", False):  # 5xx / temporarily_unavailable at Google
                        raise NotSent("Google sign-in service unavailable") from exc
                    # Revoked, or expired (e.g. OAuth app left in "Testing": 7-day tokens).
                    log.warning("Google refresh failed: %s", exc)
                    self._secrets.delete(self._key)
                    self._credentials = None
                    raise AuthRequired("Google sign-in expired") from exc
                except google.auth.exceptions.TransportError as exc:
                    raise NotSent("Cannot reach Google") from exc
            self._credentials = credentials
            token = credentials.token
            if not isinstance(token, str):
                raise AuthRequired("Google returned no access token")
            return token

    def _load(self) -> Credentials:
        refresh_token = self._secrets.get(self._key)
        if refresh_token is None:
            raise AuthRequired("Google Calendar is not connected")
        client = _client_info(self._client_secret_path)
        return Credentials(  # type: ignore[no-untyped-call]
            token=None,
            refresh_token=refresh_token,
            token_uri=client.get("token_uri", TOKEN_URI),
            client_id=client["client_id"],
            client_secret=client["client_secret"],
            # What was granted at the sign-in: asking for a newer scope here would end the connection.
            scopes=None,
        )


def _client_info(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise AuthRequired(f"Missing {path.name}") from exc
    except (OSError, ValueError) as exc:
        raise AuthRequired(f"{path.name} cannot be read as JSON") from exc
    info = data.get("installed") if isinstance(data, dict) else None
    if not isinstance(info, dict) or not {"client_id", "client_secret"} <= info.keys():
        raise AuthRequired(f"{path.name} is not a 'Desktop app' OAuth client")
    return info
