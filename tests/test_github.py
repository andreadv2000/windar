from datetime import date, datetime
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx

from test_sync import END, START, Env
from wincal.bridge import Api
from wincal.services.errors import AuthRequired, ServiceError, ServiceUnavailable
from wincal.services.github import BASE_URL, GitHubClient
from wincal.services.secrets import GITHUB_TOKEN

REPO = "anna/windar"
KEY = f"github:{REPO}"


def raw_repo(name: str = REPO, **over: Any) -> dict[str, Any]:
    return {"full_name": name, "archived": False, "fork": False, **over}


def raw_milestone(number: int = 3, **over: Any) -> dict[str, Any]:
    return {
        "number": number,
        "title": "v1.0",
        "description": "First release",
        "html_url": f"https://github.com/{REPO}/milestone/{number}",
        "due_on": "2026-12-20T08:00:00Z",
        **over,
    }


def raw_release(**over: Any) -> dict[str, Any]:
    return {
        "id": 9,
        "name": "Windar 0.9",
        "tag_name": "v0.9",
        "body": "Fixes",
        "html_url": f"https://github.com/{REPO}/releases/tag/v0.9",
        "draft": False,
        "published_at": "2026-12-10T12:00:00Z",
        **over,
    }


def raw_review(name: str = REPO, number: int = 7) -> dict[str, Any]:
    return {
        "number": number,
        "title": "Add GitHub",
        "html_url": f"https://github.com/{name}/pull/{number}",
        "repository_url": f"{BASE_URL}/repos/{name}",
    }


class GitHubServer:
    """Answers like api.github.com for one or more repositories."""

    def __init__(self, router: respx.MockRouter) -> None:
        self.user = router.get("/user").respond(json={"login": "anna"})
        self.repos = router.get("/user/repos").respond(json=[raw_repo()])
        self.milestones = router.get(f"/repos/{REPO}/milestones").respond(json=[raw_milestone()])
        self.releases = router.get(f"/repos/{REPO}/releases").respond(json=[raw_release()])
        self.search = router.get("/search/issues").respond(json={"items": [raw_review()]})


@pytest.fixture
def github() -> Any:
    with respx.mock(base_url=BASE_URL, assert_all_called=False) as router:
        yield GitHubServer(router)


@pytest.fixture
def env(tmp_path: Path) -> Env:
    env = Env(tmp_path)
    env.secrets.set(GITHUB_TOKEN, "token")
    return env


class TestClient:
    def test_a_milestone_lasts_all_of_its_due_day(self, github: GitHubServer) -> None:
        (event,) = GitHubClient("token").milestones(REPO)
        assert (event.start, event.end, event.all_day) == (date(2026, 12, 20), date(2026, 12, 21), True)
        assert (event.id, event.calendar_id) == (f"{KEY}:milestone:3", KEY)
        assert (event.title, event.can_modify) == ("v1.0", False)
        assert event.link == f"https://github.com/{REPO}/milestone/3"

    def test_a_milestone_without_a_due_date_is_left_out(self, github: GitHubServer) -> None:
        github.milestones.respond(json=[raw_milestone(due_on=None)])
        assert GitHubClient("token").milestones(REPO) == []

    def test_a_release_is_on_the_local_day_it_came_out(self, github: GitHubServer) -> None:
        github.releases.respond(json=[raw_release(), raw_release(id=10, draft=True, published_at=None)])
        (event,) = GitHubClient("token").releases(REPO)
        assert event.start == datetime.fromisoformat("2026-12-10T12:00:00Z").astimezone().date()
        assert event.title == "Windar 0.9"

    def test_a_release_without_a_name_has_its_tag(self, github: GitHubServer) -> None:
        github.releases.respond(json=[raw_release(name=None)])
        assert GitHubClient("token").releases(REPO)[0].title == "v0.9"

    def test_reviews_are_undated_tasks_of_the_chosen_repositories(self, github: GitHubServer) -> None:
        github.search.respond(json={"items": [raw_review(), raw_review("anna/other")]})
        (task,) = GitHubClient("token").reviews({REPO})
        assert (task.id, task.project_id, task.due) == (f"{KEY}:pull:7", KEY, None)
        assert (task.content, task.can_modify) == ("Add GitHub", False)
        assert "review-requested:@me" in github.search.calls.last.request.url.params["q"]

    def test_repository_names_are_compared_without_case(self, github: GitHubServer) -> None:
        github.search.respond(json={"items": [raw_review("Anna/Windar")]})
        (task,) = GitHubClient("token").reviews({REPO})
        assert task.project_id == KEY

    def test_every_page_is_read(self, github: GitHubServer) -> None:
        more = {"Link": f'<{BASE_URL}/user/repos?page=2>; rel="next"'}
        github.repos.side_effect = [
            httpx.Response(200, json=[raw_repo("a/one")], headers=more),
            httpx.Response(200, json=[raw_repo("a/two")]),
        ]
        assert GitHubClient("token").repositories() == ["a/one", "a/two"]

    def test_the_token_never_goes_to_another_site(self, github: GitHubServer) -> None:
        more = {"Link": '<https://evil.example/repos>; rel="next"'}
        github.repos.respond(json=[raw_repo()], headers=more)
        with pytest.raises(ServiceError):
            GitHubClient("token").repositories()

    def test_forks_and_archived_repositories_are_not_offered(self, github: GitHubServer) -> None:
        github.repos.respond(
            json=[raw_repo("a/fork", fork=True), raw_repo("a/old", archived=True), raw_repo()]
        )
        assert GitHubClient("token").repositories() == [REPO]

    @pytest.mark.parametrize("name", ["../user", "a/..", "a/b/c", "a", "a/b?x=1", "a/b\n"])
    def test_only_real_names_are_put_in_an_address(self, github: GitHubServer, name: str) -> None:
        with pytest.raises(ValueError, match="repository"):
            GitHubClient("token").milestones(name)

    def test_a_reached_limit_is_temporary(self, github: GitHubServer) -> None:
        github.user.respond(403, json={"message": "API rate limit exceeded for user ID 1."})
        with pytest.raises(ServiceUnavailable):
            GitHubClient("token").check_token()


class TestSync:
    def test_nothing_is_read_until_a_repository_is_chosen(self, env: Env, github: GitHubServer) -> None:
        snapshot = env.sync.load(START, END)
        assert [c.id for c in snapshot.calendars] == ["c"]
        assert not github.milestones.called
        assert not github.search.called

    def test_a_chosen_repository_is_a_read_only_calendar(self, env: Env, github: GitHubServer) -> None:
        env.sync.set_shown(KEY, True)
        snapshot = env.sync.load(START, END)
        calendar = next(c for c in snapshot.calendars if c.id == KEY)
        assert (calendar.name, calendar.can_write) == (REPO, False)
        assert [e.title for e in snapshot.events if e.calendar_id == KEY] == ["v1.0"]
        assert [t.content for t in snapshot.undated] == ["Add GitHub"]
        assert not github.releases.called  # off until turned on

    def test_each_kind_can_be_turned_on_and_off(self, env: Env, github: GitHubServer) -> None:
        env.sync.set_shown(KEY, True)
        env.sync.set_shown("github-kind:releases", True)
        env.sync.set_shown("github-kind:milestones", False)
        env.sync.set_shown("github-kind:reviews", False)
        snapshot = env.sync.load(START, END)
        assert [e.title for e in snapshot.events if e.calendar_id == KEY] == ["Windar 0.9"]
        assert snapshot.undated == []

    def test_only_the_days_asked_for(self, env: Env, github: GitHubServer) -> None:
        github.milestones.respond(json=[raw_milestone(due_on="2027-01-01T08:00:00Z")])
        env.sync.set_shown(KEY, True)
        assert [e for e in env.sync.load(START, END).events if e.calendar_id == KEY] == []

    def test_what_was_known_stays_while_github_is_down(self, env: Env, github: GitHubServer) -> None:
        env.sync.set_shown(KEY, True)
        env.sync.load(START, END)
        for route in (github.milestones, github.search):
            route.mock(side_effect=httpx.ConnectError("offline"))
        snapshot = env.sync.load(START, END, force=True)
        assert [e.title for e in snapshot.events if e.calendar_id == KEY] == ["v1.0"]
        assert [t.content for t in snapshot.undated] == ["Add GitHub"]
        assert snapshot.status.offline
        assert snapshot.status.message == "GitHub unavailable"

    def test_one_repository_that_fails_leaves_the_others(self, env: Env, github: GitHubServer) -> None:
        env.sync.set_shown(KEY, True)
        env.sync.set_shown("github:anna/gone", True)
        with respx.mock(base_url=BASE_URL, assert_all_called=False) as router:
            GitHubServer(router)
            router.get("/repos/anna/gone/milestones").respond(404)
            snapshot = env.sync.load(START, END)
        assert [e.title for e in snapshot.events if e.calendar_id == KEY] == ["v1.0"]
        assert snapshot.status.message == "anna/gone unavailable"

    def test_todoist_being_down_does_not_double_the_reviews(self, env: Env, github: GitHubServer) -> None:
        env.sync.set_shown(KEY, True)
        env.sync.load(START, END)
        env.todoist.fail = ServiceUnavailable("down")
        github.search.respond(json={"items": []})
        snapshot = env.sync.load(START, END, force=True)
        assert [t.id for t in snapshot.tasks if t.id == "t1"] == ["t1"]
        assert snapshot.undated == []  # GitHub answered: it was reviewed

    def test_an_expired_token_asks_for_a_new_one(self, env: Env, github: GitHubServer) -> None:
        env.sync.set_shown(KEY, True)
        github.milestones.respond(401)
        github.search.respond(401)
        assert env.sync.load(START, END).status.message == "GitHub needs a new token"

    def test_search_finds_milestones_and_reviews(self, env: Env, github: GitHubServer) -> None:
        env.sync.set_shown(KEY, True)
        github.milestones.respond(json=[raw_milestone(due_on="2028-03-01T08:00:00Z", title="Big day")])
        assert [e.title for e in env.sync._search_github(lambda *t: "Big day" in t, [])[0]] == ["Big day"]
        assert [t.content for t in env.sync._search_github(lambda *t: "Add GitHub" in t, [])[1]] == [
            "Add GitHub"
        ]

    def test_nothing_of_github_can_be_changed(self, env: Env, github: GitHubServer) -> None:
        env.sync.set_shown(KEY, True)
        (review,) = env.sync.load(START, END).undated
        with pytest.raises(ServiceError, match="GitHub"):
            env.sync.set_task_completed(review.id, True)
        with pytest.raises(ServiceError, match="GitHub"):
            env.sync.delete_task(review.id)
        with pytest.raises(ServiceError, match="GitHub"):
            env.sync.delete_event(f"{KEY}:milestone:3")


class TestConnecting:
    def test_a_refused_token_is_not_kept(self, tmp_path: Path, github: GitHubServer) -> None:
        env = Env(tmp_path)
        github.user.respond(401)
        with pytest.raises(AuthRequired):
            env.sync.connect_github("wrong")
        assert not env.sync.github_connected()

    def test_disconnecting_forgets_the_token_and_the_names(self, env: Env, github: GitHubServer) -> None:
        env.sync.set_shown(KEY, True)
        env.sync.disconnect_github()
        assert not env.sync.github_connected()
        assert "windar" not in (env.sync._visibility._path.read_text() if env.sync._visibility else "")
        assert KEY not in [c.id for c in env.sync.load(START, END).calendars]

    def test_a_new_token_keeps_the_chosen_repositories(self, env: Env, github: GitHubServer) -> None:
        env.sync.set_shown(KEY, True)
        env.sync.connect_github(" new ")
        assert env.secrets.get(GITHUB_TOKEN) == "new"
        assert KEY in [c.id for c in env.sync.load(START, END).calendars]

    def test_the_menu_lists_only_chosen_repositories_without_asking_github(
        self, env: Env, github: GitHubServer
    ) -> None:
        env.sync.set_shown(KEY, False)  # hidden, but still one of the chosen
        options = env.sync.show_options()
        assert [(o.key, o.name, o.shown) for o in options["github"] or []] == [(KEY, REPO, False)]
        assert [(o.key, o.shown) for o in options["githubKinds"] or []] == [
            ("github-kind:milestones", True),
            ("github-kind:reviews", True),
            ("github-kind:releases", False),
        ]
        assert not github.repos.called
        env.secrets.delete(GITHUB_TOKEN)
        assert env.sync.show_options()["github"] is None

    def test_the_list_to_choose_from_starts_all_off(self, env: Env, github: GitHubServer) -> None:
        env.sync.set_shown("github:org/archived", True)
        found = env.sync.github_repositories()
        assert [(o.key, o.shown) for o in found] == [("github:org/archived", True), (KEY, False)]


class TestBridge:
    def test_connect_choose_and_drop(self, tmp_path: Path, github: GitHubServer) -> None:
        env = Env(tmp_path)
        api = Api(env.sync, env.sync._google_auth)
        api.connect_github("token")
        assert api.connection_status()["github"] == {"connected": True}
        api.set_shown(KEY, True)
        assert api.github_repositories()[0]["shown"] is True
        api.forget_shown([KEY])
        assert api.show_options()["github"] == []
        api.disconnect_github()
        assert api.connection_status()["github"] == {"connected": False}

    @pytest.mark.parametrize("key", ["github:../user", "github:a", "github:a/b/c", "github-kind:commits"])
    def test_wrong_keys_are_refused(self, env: Env, key: str) -> None:
        with pytest.raises(ValueError, match="Unknown calendar"):
            Api(env.sync, env.sync._google_auth).set_shown(key, True)

    def test_github_pages_can_be_opened(self, env: Env, monkeypatch: pytest.MonkeyPatch) -> None:
        opened: list[str] = []
        monkeypatch.setattr("webbrowser.open", opened.append)
        api = Api(env.sync, env.sync._google_auth)
        api.open_link(f"https://github.com/{REPO}/pull/7")
        with pytest.raises(ValueError, match="can be opened"):
            api.open_link("https://github.com.evil.example/x")
        assert opened == [f"https://github.com/{REPO}/pull/7"]
