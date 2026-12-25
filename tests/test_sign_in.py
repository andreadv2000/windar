"""Signing in with Windar's own keys, beside the accounts that have a key of the user's own."""

import json
import runpy
import socket
import threading
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import urlopen

import httpx
import pytest
from google.oauth2.credentials import Credentials

from test_changes import World
from wincal import accounts as accounts_module
from wincal.bridge import Api
from wincal.services.app_keys import AppKeys, load_app_keys, read_app_keys
from wincal.services.browser_auth import _AnswerServer
from wincal.services.errors import AuthRequired, ServiceError
from wincal.services.google_auth import SCOPES, GoogleAuth
from wincal.services.microsoft import MicrosoftAuth
from wincal.services.secrets import GOOGLE_REFRESH_TOKEN, TODOIST_SIGN_IN, TODOIST_TOKEN, MemoryStore
from wincal.services.todoist import TodoistAuth, TodoistClient

GITHUB_ID = "Iv23li0123456789abcd"
TODOIST_ID = "tdd_" + "0a" * 16
MS_ID = "1a2b3c4d-1a2b-1a2b-1a2b-1a2b3c4d5e6f"
FILE = {
    "google": {"client_id": "windar-1.apps.googleusercontent.com", "client_secret": "GOCSPX-hush"},
    "microsoft": MS_ID,
    "todoist": TODOIST_ID,
    "github": {"client_id": GITHUB_ID, "app": "windar"},
}


@pytest.fixture
def keys(tmp_path: Path) -> AppKeys:
    path = tmp_path / "app_keys.json"
    path.write_text(json.dumps(FILE))
    return read_app_keys(path)


class Browser:
    """Stands for Google's page: notes which client asked, and grants `scopes`."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.clients: list[str] = []
        self.scopes: list[str] | None = SCOPES
        self.closed = False

        class Flow:
            def __init__(flow, client: str) -> None:  # noqa: N805
                flow.client = client

            def run_local_server(flow, **_: object) -> Credentials:  # noqa: N805
                self.clients.append(flow.client)
                if self.closed:
                    raise TimeoutError
                return Credentials(  # type: ignore[no-untyped-call]
                    token="t",  # noqa: S106
                    refresh_token=f"r{len(self.clients)}",
                    granted_scopes=self.scopes,
                )

        monkeypatch.setattr(
            "wincal.services.google_auth.InstalledAppFlow.from_client_config",
            lambda config, _: Flow(config["installed"]["client_id"]),
        )


@pytest.fixture
def browser(monkeypatch: pytest.MonkeyPatch) -> Browser:
    return Browser(monkeypatch)


def own_key(path: Path, client: str = "mine") -> Path:
    path.write_text(json.dumps({"installed": {"client_id": client, "client_secret": "s"}}))
    return path


# ---- the file ------------------------------------------------------------------------------------


def test_keys_are_optional(tmp_path: Path) -> None:
    assert load_app_keys(tmp_path / "none.json") == AppKeys()


@pytest.mark.parametrize(
    "wrong",
    [
        "{",
        json.dumps({"microsoft": "GOCSPX-hush"}),
        json.dumps({"todoist": "GOCSPX-hush"}),
        json.dumps({"github": {"client_id": "GOCSPX-hush", "app": "windar"}}),
        json.dumps({"github": {"client_id": GITHUB_ID, "app": "../GOCSPX-hush"}}),
        json.dumps({"google": {"client_id": "x", "client_secret": "GOCSPX-hush"}}),
        json.dumps({"google": {"client_id": "x", "client_secret": ["GOCSPX-hush"]}}),
    ],
)
def test_a_wrong_file_is_ignored_without_quoting_it(
    tmp_path: Path, wrong: str, caplog: pytest.LogCaptureFixture
) -> None:
    path = tmp_path / "app_keys.json"
    path.write_text(wrong)
    assert load_app_keys(path) == AppKeys()
    assert "Ignoring" in caplog.text and "hush" not in caplog.text


def test_the_secret_is_not_in_the_text_of_the_keys(keys: AppKeys) -> None:
    assert "hush" not in repr(keys)


def test_a_public_build_wants_the_public_keys(keys: AppKeys) -> None:
    script = Path(__file__).parents[1] / "packaging" / "check_keys.py"
    problem = runpy.run_path(str(script))["problem"]
    assert problem(keys) is None
    assert problem(replace(keys, test=True))
    assert problem(replace(keys, github="")) and problem(AppKeys())


# ---- Google --------------------------------------------------------------------------------------


def test_an_account_keeps_the_key_it_was_made_with(
    tmp_path: Path, keys: AppKeys, monkeypatch: pytest.MonkeyPatch
) -> None:
    used: list[Any] = []

    def refresh(self: Credentials, _: object) -> None:
        used.append(self.client_id)
        self.token = "t"  # noqa: S105

    monkeypatch.setattr(Credentials, "refresh", refresh)
    store = MemoryStore({GOOGLE_REFRESH_TOKEN: "r"})
    mine = own_key(tmp_path / "client_secret.json")
    GoogleAuth(mine, store, windar_key=keys.google).access_token()
    GoogleAuth(tmp_path / "none.json", store, windar_key=keys.google).access_token()
    assert used == ["mine", FILE["google"]["client_id"]]  # type: ignore[index]


def test_one_click_sets_the_own_key_aside(tmp_path: Path, keys: AppKeys, browser: Browser) -> None:
    store = MemoryStore({GOOGLE_REFRESH_TOKEN: "old"})
    mine = own_key(tmp_path / "client_secret.json")
    auth = GoogleAuth(mine, store, windar_key=keys.google)
    browser.closed = True
    with pytest.raises(AuthRequired):
        auth.authorize(one_click=True)
    assert auth.is_configured() and store.get(GOOGLE_REFRESH_TOKEN) == "old"  # nothing changed
    browser.closed = False
    auth.authorize(one_click=True)
    assert not auth.is_configured() and store.get(GOOGLE_REFRESH_TOKEN) == "r2"
    assert "mine" in (tmp_path / "client_secret-unused.json").read_text()
    auth.authorize()  # signing in again stays with Windar's
    assert set(browser.clients) == {FILE["google"]["client_id"]}  # type: ignore[index]


def test_signing_in_again_stays_with_the_own_key(tmp_path: Path, keys: AppKeys, browser: Browser) -> None:
    mine = own_key(tmp_path / "client_secret.json")
    GoogleAuth(mine, MemoryStore(), windar_key=keys.google).authorize()
    assert browser.clients == ["mine"]


def test_without_windars_keys_only_the_own_key_works(tmp_path: Path, browser: Browser) -> None:
    auth = GoogleAuth(tmp_path / "none.json", MemoryStore())
    assert not auth.can_sign_in()
    with pytest.raises(ServiceError, match="key of your own"):
        auth.authorize(one_click=True)
    with pytest.raises(AuthRequired, match="Missing"):
        auth.authorize()
    assert browser.clients == []


@pytest.mark.parametrize("missing", [0, 1])
def test_a_needed_permission_is_missing(
    tmp_path: Path, keys: AppKeys, browser: Browser, missing: int
) -> None:
    store = MemoryStore()
    browser.scopes = [s for n, s in enumerate(SCOPES) if n != missing]
    with pytest.raises(AuthRequired, match="needs permission"):
        GoogleAuth(tmp_path / "none.json", store, windar_key=keys.google).authorize(one_click=True)
    assert store.values == {}


@pytest.mark.parametrize("scopes", [SCOPES[:2], " ".join(SCOPES[:2]), None])
def test_the_other_permissions_can_be_left_out(
    tmp_path: Path, keys: AppKeys, browser: Browser, scopes: Any
) -> None:
    browser.scopes = scopes
    auth = GoogleAuth(tmp_path / "none.json", MemoryStore(), windar_key=keys.google)
    auth.authorize(one_click=True)
    assert auth.is_authorized()


def test_google_really_lets_a_permission_be_left_out() -> None:
    """oauthlib raises on a changed scope unless told otherwise, before Windar can look at it."""
    from oauthlib.oauth2.rfc6749.parameters import (  # type: ignore[import-untyped]  # noqa: PLC0415
        parse_token_response,
    )

    body = json.dumps({"access_token": "t", "token_type": "Bearer", "scope": " ".join(SCOPES[:2])})
    assert parse_token_response(body, scope=SCOPES)["scope"] == SCOPES[:2]


def test_a_second_account_does_not_borrow_the_firsts_key(
    tmp_path: Path, keys: AppKeys, browser: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = World(tmp_path)  # its first account has a key of its own
    accounts = world.sync.accounts
    accounts._path, accounts.app_keys = tmp_path / "accounts.json", keys
    accounts._first_address = "first@example.com"
    monkeypatch.setattr(accounts_module, "google_address", lambda _: "second@example.com")
    api = Api(world.sync, world.auth)
    assert api.connection_status()["google"]["oneClick"] and api.connection_status()["microsoft"]["oneClick"]
    waiting = own_key(accounts.new_key_file())
    api.connect_google(True, True)
    assert browser.clients == [FILE["google"]["client_id"]]  # type: ignore[index]
    assert not accounts.key_file("google-2").exists()
    assert waiting.exists() and world.auth.is_configured()
    api.disconnect_account("google-2")
    api.connect_google(True)
    assert browser.clients[-1] == "mine"
    assert accounts.key_file("google-2").exists() and not waiting.exists()


# ---- Microsoft -----------------------------------------------------------------------------------


def test_microsoft_with_windars_id(tmp_path: Path, keys: AppKeys, monkeypatch: pytest.MonkeyPatch) -> None:
    world = World(tmp_path)
    accounts = world.sync.accounts
    accounts._path = tmp_path / "accounts.json"
    monkeypatch.setattr(MicrosoftAuth, "address", lambda _: "me@example.com")
    api = Api(world.sync, world.auth)
    with pytest.raises(ServiceError, match="application ID"):
        api.connect_microsoft()  # no key: nothing opens
    accounts.app_keys = keys
    monkeypatch.setattr(MicrosoftAuth, "authorize", lambda self: self._secrets.set(self._key, "r"))
    api.connect_microsoft()
    assert json.loads(accounts._path.read_text())[0]["client_id"] == MS_ID


@pytest.mark.parametrize(
    ("said", "shown"),
    [
        ("AADSTS90094: The grant requires admin permission.", "administrator"),
        ("AADSTS65004: User declined to consent.", "not completed"),
    ],
)
def test_microsoft_says_why_it_refused(said: str, shown: str) -> None:
    def refuse(url: str) -> None:
        query = parse_qs(urlsplit(url).query)
        answer = urlencode({"error": "access_denied", "error_description": said, "state": query["state"][0]})
        back = f"{query['redirect_uri'][0]}/?{answer}"
        threading.Thread(target=lambda: urlopen(back).close()).start()  # noqa: S310

    http = httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(500)))
    with pytest.raises(AuthRequired, match=shown):
        MicrosoftAuth(MS_ID, MemoryStore(), "k", http).authorize(refuse)


# ---- Todoist -------------------------------------------------------------------------------------


class TodoistServer:
    """Its token endpoint. Every refresh token works once."""

    def __init__(self) -> None:
        self.forms: list[dict[str, list[str]]] = []
        self.scope = "data:read_write data:delete"
        self.good = "code"
        self.seen: list[str] = []
        """The tokens the API was asked with."""

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if "/oauth/" not in request.url.path:
            self.seen.append(request.headers["Authorization"])
            return httpx.Response(200, json={"results": []})
        form = parse_qs(request.content.decode())
        self.forms.append(form)
        if (form.get("code") or form["refresh_token"]) != [self.good]:
            return httpx.Response(400, json={"error": "invalid_grant"})
        n = len(self.forms)
        self.good = f"r{n}"
        answer = {
            "access_token": f"a{n}",
            "refresh_token": self.good,
            "expires_in": 3600,
            "scope": self.scope,
        }
        return httpx.Response(200, json=answer)

    def client(self) -> httpx.Client:
        return httpx.Client(transport=httpx.MockTransport(self))

    def approve(self, url: str) -> None:
        query = parse_qs(urlsplit(url).query)
        assert query["client_id"] == [TODOIST_ID] and "client_secret" not in query
        back = f"{query['redirect_uri'][0]}?{urlencode({'code': 'code', 'state': query['state'][0]})}"
        threading.Thread(target=lambda: urlopen(back).close()).start()  # noqa: S310


def test_todoist_replaces_its_token_every_hour() -> None:
    server, store = TodoistServer(), MemoryStore()
    auth = TodoistAuth(TODOIST_ID, store, "k", server.client())
    auth.authorize(server.approve)
    api = TodoistClient(auth.access_token, server.client())
    api.check_token()
    auth.invalidate()
    api.check_token()
    assert server.seen == ["Bearer a1", "Bearer a2"]
    assert store.get("k") == "r2"
    assert len(server.forms[0]["code_verifier"][0]) >= 43
    store.set("k", "used before")
    auth.invalidate()
    with pytest.raises(AuthRequired):
        api.check_token()
    assert not auth.is_authorized()


def test_todoist_needs_full_access() -> None:
    server, store = TodoistServer(), MemoryStore()
    server.scope = "data:read"
    with pytest.raises(AuthRequired, match="full access"):
        TodoistAuth(TODOIST_ID, store, "k", server.client()).authorize(server.approve)
    assert store.values == {}


def test_todoist_with_a_token_or_a_sign_in(
    tmp_path: Path, keys: AppKeys, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = World(tmp_path)  # connected with an API token
    api = Api(world.sync, world.auth)
    with pytest.raises(ServiceError, match="key of your own"):
        api.connect_todoist()
    given: list[object] = []
    make = world.sync._todoist_factory

    def factory(token: str | Callable[[], str]) -> TodoistClient:
        given.append(token)
        return make("t")

    monkeypatch.setattr(world.sync, "_todoist_factory", factory)
    world.sync.accounts.app_keys = keys
    monkeypatch.setattr(TodoistAuth, "authorize", lambda self: self._secrets.set(self._key, "r"))
    api.connect_todoist()
    assert TODOIST_TOKEN not in world.secrets.values and world.sync.todoist_connected()
    assert world.load().status.todoist == "ok"
    assert given == [world.sync._todoist_auth.access_token]
    api.connect_todoist("my own token")
    assert TODOIST_SIGN_IN not in world.secrets.values and world.sync.todoist_connected()
    api.connect_todoist()
    api.disconnect_todoist()
    assert not world.sync.todoist_connected()


def test_disconnecting_ends_a_sign_in_still_open() -> None:
    server, store = TodoistServer(), MemoryStore()
    auth = TodoistAuth(TODOIST_ID, store, "k", server.client())

    def approve_late(url: str) -> None:
        auth.sign_out()
        server.approve(url)

    with pytest.raises(AuthRequired, match="not completed"):
        auth.authorize(approve_late)
    assert store.values == {}


def test_a_second_todoist_sign_in_does_not_wait_for_the_first(tmp_path: Path, keys: AppKeys) -> None:
    world = World(tmp_path)
    world.sync.accounts.app_keys = keys
    with world.sync._todoist_signing_in, pytest.raises(ServiceError, match="already open"):
        world.sync.sign_in_todoist()


def test_no_other_program_can_share_the_answer_port() -> None:
    with _AnswerServer("state", "Todoist") as server, socket.socket() as other:
        other.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        with pytest.raises(OSError):
            other.bind(("127.0.0.1", server.server_port))
