"""Several calendar accounts together: a second Google one, Outlook and iCloud, with whole changes."""

import json
from collections.abc import Callable
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit
from urllib.request import urlopen

import httpx
import keyring
import pytest

from fake_accounts import ICLOUD_CALENDAR, ME, OUTLOOK_CALENDAR, ICloudServer, OutlookServer, at
from fake_services import FakeServer, GoogleServer
from test_changes import World, _start, edit, new_event
from wincal.accounts import Account, AccountService, PrefixedClient
from wincal.bridge import Api
from wincal.models import Repeat
from wincal.services import microsoft
from wincal.services.errors import AuthRequired, Conflict, ServiceError
from wincal.services.event_api import EventApi
from wincal.services.google_calendar import CalendarClient, GoogleApi
from wincal.services.icloud import ICloudApi, ICloudAuth
from wincal.services.microsoft import GraphApi, MicrosoftAuth
from wincal.services.secrets import TODOIST_TOKEN, KeyringStore, MemoryStore

DAY = timedelta(days=1)
SERVICES = ["google-2", "microsoft-1", "icloud-1"]


class SignIn:
    def __init__(self) -> None:
        self.on = True

    def is_authorized(self) -> bool:
        return self.on

    def invalidate(self) -> None:
        pass

    def sign_out(self) -> None:
        self.on = False


class Accounts(World):
    """The usual world with one more account of each kind."""

    def start(self) -> None:
        super().start()
        if not hasattr(self, "servers"):
            second = GoogleServer()
            second.calendars = {"work": {}}
            self.servers: dict[str, FakeServer] = {
                "google-2": second,
                "microsoft-1": OutlookServer(),
                "icloud-1": ICloudServer(),
            }
            self.sign_ins = {name: SignIn() for name in self.servers}
        apple = ICloudAuth(ME, MemoryStore({"p": "abcd-efgh"}), "p")
        apis: dict[str, EventApi] = {
            "google-2": GoogleApi(lambda: "t", self.servers["google-2"].client()),
            "microsoft-1": GraphApi(
                lambda: "t", ME, self.servers["microsoft-1"].client(), lambda: "W. Europe Standard Time"
            ),
            "icloud-1": ICloudApi(apple, self.servers["icloud-1"].client()),
        }
        self.sync.accounts._first_address = "first@example.com"
        self.sync.accounts._more = [
            Account(
                name, _service(name), ME, self.sign_ins[name], PrefixedClient(f"{name}:", CalendarClient(api))
            )
            for name, api in apis.items()
        ]

    def calendar(self, account: str) -> str:
        raw = {"google-2": "work", "microsoft-1": OUTLOOK_CALENDAR, "icloud-1": ICLOUD_CALENDAR}[account]
        return f"{account}:{raw}"

    def later(self) -> None:
        self.now += timedelta(minutes=10)
        self.load()


def _service(account: str) -> AccountService:
    return {"google-2": "google", "microsoft-1": "microsoft", "icloud-1": "icloud"}[account]  # type: ignore[return-value]


@pytest.fixture
def world(tmp_path: Path) -> Accounts:
    return Accounts(tmp_path)


@pytest.fixture(params=SERVICES)
def account(request: pytest.FixtureRequest) -> str:
    return str(request.param)


def add(world: Accounts, account: str, **more: Any) -> None:
    world.sync.create_event(new_event(calendar_id=world.calendar(account), **more))


def test_all_accounts_are_shown_together(world: Accounts) -> None:
    for name in SERVICES:
        add(world, name, title=name)
    world.sync.create_event(new_event("first"))
    snapshot = world.load()
    assert {e.title for e in snapshot.events} == {"first", *SERVICES}
    assert [c.name for c in snapshot.calendars] == ["c", "d", "work", "Work", "Home"]
    assert all(e.id.startswith(f"{e.title}:") for e in snapshot.events if e.title != "first")
    assert {c.color for c in snapshot.calendars} >= {"#33bab1", "#FF2968"}
    world.secrets.delete(TODOIST_TOKEN)
    options = world.sync.show_options()
    assert [o.account for o in options["accounts"] or []] == ["microsoft-1", "icloud-1"]
    assert [o.account for o in options["google"] or []] == ["google", "google", "google-2"]


def test_an_event_is_made_changed_deleted_and_brought_back(world: Accounts, account: str) -> None:
    add(world, account, location="Hall", notes="Bring water", alert=30)
    opened = world.event("Gym", 8)
    assert (opened.location, opened.description, opened.reminders) == ("Hall", "Bring water", [30])
    assert (opened.start, opened.end) == (at(8, 10), at(8, 11))
    world.sync.update_event(opened, edit(opened, title="Yoga", by=DAY, alert="none"))
    changed = world.event("Yoga", 9)
    assert (changed.location, changed.reminders, changed.start) == ("Hall", [], at(9, 10))
    world.sync.undo()
    assert (world.days("Gym"), world.days("Yoga")) == ([8], [])
    world.sync.redo()
    assert world.days("Yoga") == [9]
    world.sync.delete_event(world.event("Yoga").id)
    assert world.days("Yoga") == []
    world.sync.undo()
    assert world.days("Yoga") == [9]
    world.sync.undo()  # about the event that came back, whatever its id is now
    assert (world.days("Gym"), world.days("Yoga")) == ([8], [])


def test_an_all_day_event(world: Accounts, account: str) -> None:
    add(world, account, title="Trip", start="2026-12-24", end="2026-12-27", all_day=True)
    trip = next(e for e in world.load().events if e.title == "Trip")
    assert (trip.start, trip.end, trip.all_day) == (date(2026, 12, 24), date(2026, 12, 27), True)


def test_a_series(world: Accounts, account: str) -> None:
    repeat = Repeat(freq="weekly", days=["TU", "FR"], until=date(2026, 12, 29))
    add(world, account, recurrence=repeat)
    assert world.days("Gym") == [8, 11, 15, 18, 22, 25, 29]
    assert world.sync.event_series(world.event("Gym").id).repeat == repeat
    opened = world.event("Gym", 11)
    world.sync.update_event(opened, edit(opened, title="Yoga", by=timedelta(hours=2)))
    assert (world.days("Yoga"), _start(world.event("Yoga")).hour) == ([11], 12)
    world.sync.delete_event(world.event("Gym", 15).id)
    assert world.days("Gym") == [8, 18, 22, 25, 29]
    opened = world.event("Gym", 22)
    world.sync.update_event(opened, edit(opened, title="Swim"), "following")
    assert (world.days("Gym"), world.days("Swim")) == ([8, 18], [22, 25, 29])
    world.sync.undo()
    assert (world.days("Gym"), world.days("Swim")) == ([8, 18, 22, 25, 29], [])
    world.sync.delete_event(world.event("Gym", 22).id, scope="following")
    assert (world.days("Gym"), world.days("Yoga")) == ([8, 18], [11])
    world.sync.delete_event(world.event("Gym", 8).id, scope="all")
    assert world.days("Gym") == world.days("Yoga") == []
    world.sync.undo()
    assert set(world.days("Gym")) >= {8, 18}


def test_moving_a_whole_series(world: Accounts, account: str) -> None:
    add(world, account, recurrence=Repeat(freq="weekly", count=3))
    opened = world.event("Gym", 15)
    world.sync.update_event(opened, edit(opened, by=timedelta(days=1, hours=1)), "all")
    assert (world.days("Gym"), _start(world.event("Gym")).hour) == ([9, 16, 23], 11)
    world.sync.undo()
    assert (world.days("Gym"), _start(world.event("Gym")).hour) == ([8, 15, 22], 10)


def test_offline_changes_are_sent_later(world: Accounts, account: str) -> None:
    server = world.servers[account]
    world.load()
    server.offline = True
    add(world, account)
    waiting = world.event("Gym")
    assert waiting.pending
    world.sync.update_event(waiting, edit(waiting, title="Yoga"))
    server.offline = False
    world.start()  # the app was closed in between
    world.later()
    assert (world.days("Gym"), world.days("Yoga")) == ([], [8])
    assert world.load().status.pending == 0


@pytest.mark.parametrize("action", ["create", "change", "delete", "split"])
def test_a_lost_answer_repeats_nothing(world: Accounts, account: str, action: str) -> None:
    server = world.servers[account]
    add(world, account, title="Old", day=9)
    add(world, account, title="Series", recurrence="weekly")
    single, second = world.event("Old"), world.event("Series", 15)
    server.lose_answers = 1
    actions: dict[str, Callable[[], object]] = {
        "create": lambda: add(world, account),
        "change": lambda: world.sync.update_event(single, edit(single, title="New")),
        "delete": lambda: world.sync.delete_event(single.id),
        "split": lambda: world.sync.update_event(second, edit(second, title="Rest"), "following"),
    }
    actions[action]()
    world.later()
    assert world.load().status.problems == []
    split = action == "split"
    assert world.days("Gym") == ([8] if action == "create" else [])
    assert world.days("Old") == ([] if action in ("change", "delete") else [9])
    assert world.days("New") == ([9] if action == "change" else [])
    assert world.days("Series") == ([8] if split else [8, 15, 22, 29])
    assert world.days("Rest") == ([15, 22, 29] if split else [])


def test_a_change_made_elsewhere_is_not_overwritten(world: Accounts, account: str) -> None:
    add(world, account)
    opened = world.event("Gym")
    world.sync.update_event(opened, edit(opened, title="Theirs"))
    with pytest.raises(Conflict):
        world.sync.update_event(opened, edit(opened, title="Mine"))
    assert world.days("Theirs") == [8]


def test_an_account_that_fails_keeps_its_events(world: Accounts, account: str) -> None:
    add(world, account)
    world.load()
    world.servers[account].offline = True
    world.sync.create_event(new_event("Other"))
    world.now += timedelta(minutes=10)
    snapshot = world.load()
    assert {e.title for e in snapshot.events} == {"Gym", "Other"}
    assert snapshot.status.offline and "unavailable" in (snapshot.status.message or "")


def test_a_signed_out_account_says_so(world: Accounts, account: str) -> None:
    add(world, account)
    world.sign_ins[account].on = False
    world.now += timedelta(minutes=10)
    assert world.days("Gym") == []
    statuses = {a.id: a.connected for a in world.sync.account_statuses()}
    assert statuses == {"google": True, **dict.fromkeys(SERVICES, True), account: False}


def test_searching_every_account(world: Accounts) -> None:
    for name in SERVICES:
        add(world, name, title=f"Dentist {name}")
        add(world, name, title="Gym")
    found = world.sync.search("dentist")
    assert sorted(e.title for e in found.events) == sorted(f"Dentist {n}" for n in SERVICES)
    world.servers["icloud-1"].offline = True
    assert world.sync.search("dentist").unavailable == [f"iCloud ({ME})"]


def test_events_stay_in_their_account(world: Accounts) -> None:
    add(world, "microsoft-1")
    opened = world.event("Gym")
    with pytest.raises(ServiceError, match="another account"):
        world.sync.update_event(opened, edit(opened, calendar_id="c"))


def test_a_calendar_shared_between_two_accounts_is_shown_once(world: Accounts) -> None:
    second = world.servers["google-2"]
    assert isinstance(second, GoogleServer)
    second.calendars["c"] = {}
    assert [c.id for c in world.load().calendars if c.name == "c"] == ["c"]


def test_disconnecting_forgets_what_waits(world: Accounts) -> None:
    world.load()
    world.servers["microsoft-1"].offline = True
    add(world, "microsoft-1")
    world.sync.accounts._path = world.path.with_name("accounts.json")
    world.sync.disconnect_account("microsoft-1")
    world.now += timedelta(minutes=10)
    assert (world.days("Gym"), world.load().status.pending) == ([], 0)
    assert "microsoft-1" not in {a.id for a in world.sync.account_statuses()}


# ---- guests ------------------------------------------------------------------------------------


def test_outlook_guests_are_always_told(world: Accounts) -> None:
    guests: dict[str, Any] = {"guests": ["ann@example.com"], "calendar_id": world.calendar("microsoft-1")}
    with pytest.raises(ServiceError, match="always emails"):
        world.sync.create_event(new_event(notify_guests=False, **guests))
    world.sync.create_event(new_event(notify_guests=True, **guests))
    opened = world.event("Gym")
    assert {a.email for a in opened.attendees if not a.me} == {"ann@example.com"}
    with pytest.raises(ServiceError, match="always emails"):
        world.sync.delete_event(opened.id)
    world.sync.delete_event(opened.id, notify=True)
    world.sync.undo()  # not brought back: the guests would be invited anew
    assert world.days("Gym") == []


def _invited(world: Accounts) -> None:
    outlook = world.servers["microsoft-1"]
    assert isinstance(outlook, OutlookServer)
    add(world, "microsoft-1", title="Meeting")
    (raw,) = outlook.events.values()
    boss = {"emailAddress": {"address": "boss@example.com", "name": "Boss"}}
    raw |= {"isOrganizer": False, "organizer": boss, "responseStatus": {"response": "notResponded"}}
    raw["attendees"] = [{"emailAddress": {"address": ME, "name": "Me"}, "type": "required"}]
    world.now += timedelta(minutes=10)


def test_answering_an_outlook_invitation(world: Accounts) -> None:
    _invited(world)
    opened = world.event("Meeting")
    assert (opened.response_status, opened.can_modify) == ("needsAction", False)
    world.sync.answer_event(opened.id, "accepted")
    assert world.event("Meeting").response_status == "accepted"
    world.sync.answer_event(opened.id, "declined")
    assert world.days("Meeting") == []
    outlook = world.servers["microsoft-1"]
    assert isinstance(outlook, OutlookServer)
    assert [action for _, action in outlook.answers] == ["accept", "decline"]


def test_answering_an_icloud_invitation(world: Accounts) -> None:
    icloud = world.servers["icloud-1"]
    assert isinstance(icloud, ICloudServer)
    text = (
        "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:x\r\nBEGIN:VEVENT\r\nUID:m\r\nSUMMARY:Meeting\r\n"
        "DTSTART:20261208T090000Z\r\nDURATION:PT1H\r\nORGANIZER:mailto:boss@example.com\r\n"
        "ATTENDEE;PARTSTAT=ACCEPTED:mailto:boss@example.com\r\nX-KEEP:yes\r\n"
        f"ATTENDEE;PARTSTAT=NEEDS-ACTION;CN=Me:mailto:{ME}\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n"
    )
    icloud.files["odd name:1.ics"] = (text.encode(), '"a"')
    opened = world.event("Meeting")
    assert (opened.response_status, opened.can_modify) == ("needsAction", False)
    world.sync.answer_event(opened.id, "tentative")
    assert world.event("Meeting").response_status == "tentative"
    (saved,) = icloud.events()
    assert str(saved["X-KEEP"]) == "yes"  # what Windar does not know stays


# ---- connecting ----------------------------------------------------------------------------------


def test_icloud_sends_the_password_to_apple_only() -> None:
    seen: list[str] = []

    def answer(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.host)
        xml = '<multistatus xmlns="DAV:"><response><href>/</href><propstat><prop><current-user-principal>'
        xml += "<href>https://caldav.icloud.com.evil.example/1/</href></current-user-principal></prop>"
        return httpx.Response(
            207, text=f"{xml}<status>HTTP/1.1 200 OK</status></propstat></response></multistatus>"
        )

    api = ICloudApi(
        ICloudAuth(ME, MemoryStore({"p": "x"}), "p"), httpx.Client(transport=httpx.MockTransport(answer))
    )
    with pytest.raises(ServiceError, match="unexpected address"):
        list(api.calendars())
    assert seen == ["caldav.icloud.com"]


def test_microsoft_sign_in() -> None:
    asked: list[dict[str, list[str]]] = []

    def token(request: httpx.Request) -> httpx.Response:
        form = parse_qs(request.content.decode())
        asked.append(form)
        n = len(asked)
        return httpx.Response(
            200,
            json={"access_token": f"a{n}", "refresh_token": f"r{n}", "expires_in": 60 if n == 1 else 3600},
        )

    def browser(url: str) -> None:
        query = parse_qs(urlsplit(url).query)
        back, state = query["redirect_uri"][0], query["state"][0]
        with pytest.raises(OSError, match="404"):
            urlopen(f"{back}/?code=stolen&state=wrong")  # noqa: S310
        urlopen(f"{back}/?code=good&state={state}").close()  # noqa: S310

    store = MemoryStore()
    http = httpx.Client(transport=httpx.MockTransport(token))
    auth = MicrosoftAuth("1a2b3c4d-1a2b-1a2b-1a2b-1a2b3c4d5e6f", store, "k", http)

    def opened(url: str) -> None:
        import threading  # noqa: PLC0415

        threading.Thread(target=browser, args=(url,)).start()

    auth.authorize(opened)
    assert (asked[0]["code"], store.get("k")) == (["good"], "r1")
    assert len(asked[0]["code_verifier"][0]) >= 43
    assert auth.access_token() == "a2"  # the first was about to end
    assert (asked[1]["refresh_token"], store.get("k")) == (["r1"], "r2")
    with pytest.raises(ServiceError, match="application ID"):
        MicrosoftAuth("windar", store, "k", http).authorize(opened)


def test_an_expired_microsoft_sign_in_is_forgotten() -> None:
    store = MemoryStore({"k": "old"})
    refused = httpx.MockTransport(lambda _: httpx.Response(400, json={"error": "invalid_grant"}))
    auth = MicrosoftAuth("x", store, "k", httpx.Client(transport=refused))
    with pytest.raises(AuthRequired):
        auth.access_token()
    assert not auth.is_authorized()


def test_long_secrets_are_kept_in_parts(monkeypatch: pytest.MonkeyPatch) -> None:
    kept: dict[tuple[str, str], str] = {}

    def keep(service: str, key: str, value: str) -> None:
        assert len(value) <= 1280  # Windows' limit
        kept[service, key] = value

    monkeypatch.setattr(keyring, "get_password", lambda s, k: kept.get((s, k)))
    monkeypatch.setattr(keyring, "set_password", keep)
    monkeypatch.setattr(keyring, "delete_password", lambda s, k: kept.pop((s, k)))
    store = KeyringStore()
    long = "".join(chr(97 + n % 26) for n in range(3500))
    for value in ("short", long, long[:1500], "short"):
        store.set("k", value)
        assert store.get("k") == value
    assert len(kept) == 1
    store.set("k", long)
    store.delete("k")
    assert not kept


def test_more_accounts_are_remembered(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    world = World(tmp_path)
    accounts = world.sync.accounts
    accounts._path = tmp_path / "accounts.json"
    monkeypatch.setattr(MicrosoftAuth, "authorize", lambda self: self._secrets.set(self._key, "r"))
    monkeypatch.setattr(MicrosoftAuth, "address", lambda _: ME)
    api = Api(world.sync, world.auth)
    api.connect_microsoft(" 1a2b3c4d-1a2b-1a2b-1a2b-1a2b3c4d5e6f ")
    with pytest.raises(ServiceError, match="already connected"):
        api.connect_microsoft("1a2b3c4d-1a2b-1a2b-1a2b-1a2b3c4d5e6f")
    assert world.secrets.get("microsoft_token:microsoft-1") == "r"  # the first is still signed in
    assert "microsoft_token:microsoft-2" not in world.secrets.values
    text = accounts._path.read_text()
    assert json.loads(text)[0]["id"] == "microsoft-1"
    status = api.connection_status()["accounts"]
    assert [(a["id"], a["name"]) for a in status] == [("google", ""), ("microsoft-1", ME)]
    api.disconnect_account("microsoft-1")
    assert json.loads(accounts._path.read_text()) == []
    assert "microsoft_token:microsoft-1" not in world.secrets.values


# ---- translating ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "rule",
    [
        "FREQ=DAILY;INTERVAL=3",
        "FREQ=WEEKLY;BYDAY=MO,TH;UNTIL=20270131T225959Z",
        "FREQ=MONTHLY;BYMONTHDAY=8;COUNT=5",
        "FREQ=MONTHLY;BYDAY=2TU",
        "FREQ=MONTHLY;BYDAY=MO,TU,WE,TH,FR;BYSETPOS=-1",
        "FREQ=YEARLY;BYMONTH=12;BYMONTHDAY=8",
        "FREQ=YEARLY;BYMONTH=11;BYDAY=4TH",
    ],
)
def test_outlook_repetitions_there_and_back(rule: str) -> None:
    zone = at(8, 10).tzinfo
    pattern = microsoft._recurrence([f"RRULE:{rule}"], datetime(2026, 12, 8, 10), zone)  # type: ignore[arg-type]
    assert pattern is not None
    assert microsoft._rule(pattern, zone) == f"RRULE:{rule}"  # type: ignore[arg-type]


def test_windows_names_of_zones() -> None:
    assert microsoft._windows("Europe/Berlin") == "W. Europe Standard Time"
    rome = microsoft._iana(microsoft._windows("Europe/Rome"))
    summer = datetime(2026, 7, 1, 12)
    from zoneinfo import ZoneInfo  # noqa: PLC0415

    assert summer.replace(tzinfo=ZoneInfo(rome)).utcoffset() == timedelta(hours=2)
    assert microsoft._windows("UTC") == "UTC"
