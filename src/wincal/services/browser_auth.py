"""Signing in on a service's own page, in the browser: OAuth with PKCE and an answer to a local address.

For the apps a service registers without a secret (Microsoft, Todoist, and GitHub in its own way). Google
has a library of its own."""

import base64
import hashlib
import logging
import secrets as random
import socket
import threading
import time
import webbrowser
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any, ClassVar, cast
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx

from .errors import AuthRequired, NotSent
from .http import TIMEOUT, json_body
from .secrets import SecretStore

log = logging.getLogger(__name__)

SIGN_IN_TIMEOUT_S = 300
EARLY = 120
"""Seconds before its end at which an access token is replaced."""
_ENDED = {"invalid_grant", "invalid_client", "unauthorized_client", "bad_refresh_token"}
"""What a service answers when a sign-in is over, or belongs to an app that is no longer there."""


class SignIn:
    """Thread-safe. Keeps the refresh token under `key`, and the access token in memory."""

    company: ClassVar[str]
    """Whose sign-in page it is."""
    product: ClassVar[str]
    """What the user connects."""
    token_url: ClassVar[str]
    sent: ClassVar[dict[str, str]] = {}
    """What to add to every request for a token."""

    def __init__(
        self, client_id: str, secrets: SecretStore, key: str, http: httpx.Client | None = None
    ) -> None:
        self._client_id = client_id
        self._secrets = secrets
        self._key = key
        self._http = http or httpx.Client(timeout=TIMEOUT)
        self._token: tuple[str, float] | None = None
        self._sign_outs = 0
        self._lock = threading.Lock()

    def is_authorized(self) -> bool:
        return self._secrets.get(self._key) is not None

    def invalidate(self) -> None:
        with self._lock:
            self._token = None

    def sign_out(self) -> None:
        """Also ends a sign-in the user has not completed yet."""
        with self._lock:
            self._sign_outs += 1
            self._secrets.delete(self._key)
            self._token = None

    def access_token(self) -> str:
        """Raises AuthRequired or ServiceUnavailable."""
        with self._lock:
            if self._token and time.monotonic() < self._token[1]:
                return self._token[0]
            refresh = self._secrets.get(self._key)
            if refresh is None:
                raise AuthRequired(f"{self.product} is not connected")
            return self._keep(self._ask({"grant_type": "refresh_token", "refresh_token": refresh}))

    def _keep(self, answer: dict[str, Any]) -> str:
        """There is a new refresh token each time: the newest one is kept."""
        token = answer.get("access_token")
        if not isinstance(token, str):
            raise AuthRequired(f"{self.company} returned no access token")
        if isinstance(answer.get("refresh_token"), str):
            self._secrets.set(self._key, answer["refresh_token"])
        self._token = (token, time.monotonic() + float(answer.get("expires_in", 3600)) - EARLY)
        return token

    def _post(self, url: str, form: dict[str, str]) -> dict[str, Any]:
        """The answer, with an "error" in it if the service refuses."""
        data = {"client_id": self._client_id, **self.sent, **form}
        try:
            response = self._http.post(url, data=data, headers={"Accept": "application/json"})
        except httpx.TransportError as exc:
            raise NotSent(f"Cannot reach {self.company}") from exc
        if response.status_code >= httpx.codes.INTERNAL_SERVER_ERROR or response.status_code in (
            httpx.codes.TOO_MANY_REQUESTS,
            httpx.codes.REQUEST_TIMEOUT,
        ):
            raise NotSent(f"{self.company} sign-in service unavailable")
        if response.is_success:
            return json_body(response)
        try:
            return {"error": str(response.json().get("error"))}
        except (ValueError, AttributeError):
            return {"error": "unknown"}

    def _ask(self, form: dict[str, str]) -> dict[str, Any]:
        answer = self._post(self.token_url, form)
        error = answer.get("error")
        if error is None:
            return answer
        # Never the answer itself: it can hold codes.
        log.warning("%s sign-in refused: %s", self.company, error)
        if form["grant_type"] == "refresh_token" and error in _ENDED:
            self._secrets.delete(self._key)
            self._token = None
        raise AuthRequired(f"{self.company} sign-in expired")

    def _refused(self) -> AuthRequired:
        return AuthRequired(f"{self.company} sign-in was not completed")


class BrowserAuth(SignIn):
    """The service's page sends its answer to a local address."""

    authorize_url: ClassVar[str]
    asked: ClassVar[dict[str, str]]
    """What to add to the address of the sign-in page."""

    def _check_answer(self, problem: str) -> None:
        """Raises for a refusal that deserves its own words. `problem`: what the service said."""

    def _check_granted(self, answer: dict[str, Any]) -> None:
        """Raises AuthRequired if the user allowed less than Windar needs."""

    def authorize(self, open_browser: Callable[[str], object] = webbrowser.open) -> None:
        """Ask for consent in the browser (blocking, up to 5 minutes) and keep the sign-in."""
        sign_outs = self._sign_outs
        verifier = random.token_urlsafe(64)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=")
        state = random.token_urlsafe(24)
        with _AnswerServer(state, self.product) as server:
            redirect = f"http://localhost:{server.server_port}/"
            query = {
                "client_id": self._client_id,
                "response_type": "code",
                "redirect_uri": redirect,
                "state": state,
                "code_challenge": challenge.decode(),
                "code_challenge_method": "S256",
                **self.asked,
            }
            open_browser(f"{self.authorize_url}?{urlencode(query)}")
            code = server.wait(SIGN_IN_TIMEOUT_S)
        self._check_answer(server.problem)
        if code is None:
            raise self._refused()
        form = {"grant_type": "authorization_code", "code": code, "redirect_uri": redirect}
        with self._lock:
            answer = self._ask({**form, "code_verifier": verifier})
            if not answer.get("refresh_token") or sign_outs != self._sign_outs:
                raise self._refused()
            self._check_granted(answer)
            self._keep(answer)


class _AnswerServer(HTTPServer):
    """Waits on this PC for the browser to come back from the sign-in page."""

    allow_reuse_address = False

    def server_bind(self) -> None:
        # Windows would let another program listen on the same port.
        self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def __init__(self, state: str, product: str) -> None:
        super().__init__(("127.0.0.1", 0), _AnswerHandler)
        self.state = state
        self.product = product
        self.code: str | None = None
        self.problem = ""
        """What Microsoft said went wrong."""
        self.finished = False

    def wait(self, seconds: float) -> str | None:
        end = time.monotonic() + seconds
        while not self.finished and (left := end - time.monotonic()) > 0:
            self.timeout = left
            self.handle_request()
        return self.code


class _AnswerHandler(BaseHTTPRequestHandler):
    timeout = 10  # a connection that says nothing does not block the real one

    def do_GET(self) -> None:
        server = cast("_AnswerServer", self.server)
        query = parse_qs(urlsplit(self.path).query)
        ours = random.compare_digest(query.get("state", [""])[0].encode(), server.state.encode())
        if not ours:  # a favicon, or another page trying its luck
            self.send_error(404)
            return
        server.code = query.get("code", [None])[0]
        server.problem = query.get("error_description", [""])[0]
        server.finished = True
        text = (
            f"Windar is connected to {server.product}. You can close this tab."
            if server.code
            else "The sign-in was not completed. You can close this tab."
        )
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(text.encode())

    def log_message(self, format: str, *args: object) -> None:
        """Nothing: the address holds the sign-in code."""
