import logging
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest
import respx
from pydantic import BaseModel

from wincal import logs
from wincal.services.errors import NotSent, ServiceError
from wincal.services.http import send

SECRET = "s3cr3tValue0123456789"  # noqa: S105 (made up)


@pytest.fixture
def log_file(tmp_path: Path) -> Iterator[Path]:
    """The real setup, on a root logger that is put back afterwards."""
    root = logging.getLogger()
    handlers, level = root.handlers[:], root.level
    root.handlers.clear()
    logs.setup(tmp_path, debug=False)
    yield tmp_path / "wincal.log"
    for handler in root.handlers:
        handler.close()
    root.handlers[:] = handlers
    root.setLevel(level)


@pytest.mark.parametrize(
    "text",
    [
        f'"GET /?state=abc&code=4/0A{SECRET}&scope=x HTTP/1.1" 200 65',
        f"NotSent: ConnectError while calling https://moodle.example/export.php?authtoken={SECRET}",
        f"https://calendar.google.com/calendar/ical/me/private-{SECRET}/basic.ics answered 404",
        f"webcal://host.example/{SECRET}.ics",
        f"Authorization: Bearer {SECRET}",
        f"{{'refresh_token': '{SECRET}', 'error': 'x'}}",
        f"ya29.{SECRET} 1//{SECRET} GOCSPX-{SECRET} sk-ant-{SECRET} ghp_{SECRET} github_pat_{SECRET}",
        f"{SECRET}@example.com and {SECRET}%40example.com",
        f"  Input should be a date [type=date, input_value='{SECRET}, x', input_type=str]",
        f"ValueError: Expected a date, got '{SECRET}'",
        f"Add “{SECRET}” was not saved",
    ],
)
def test_nothing_private_is_left(text: str) -> None:
    assert SECRET not in logs.redact(text)


def test_what_helps_to_find_a_problem_stays() -> None:
    url = "https://www.googleapis.com/calendar/v3/users/me/calendarList"
    assert logs.redact(f"GET {url}?pageToken=abc -> 403") == f"GET {url}?*** -> 403"
    for line in ("KeyError: 'DTSTART'", "httpx.ConnectError: [Errno 11001] getaddrinfo failed"):
        assert logs.redact(line) == line


def test_the_user_folder_is_not_named() -> None:
    path = Path.home() / "Desktop" / "a.py"
    for text in (str(path), path.as_posix(), repr(str(path))):
        assert Path.home().name not in logs.redact(text)


def test_the_sign_in_code_never_reaches_the_file(log_file: Path) -> None:
    line = f'"GET /?code={SECRET} HTTP/1.1" 200 65'
    logging.getLogger("google_auth_oauthlib.flow").info(line)
    assert log_file.read_text("utf-8") == ""
    logging.getLogger("another.library").info("%s", line)  # the safety net, through the arguments
    assert "another.library" in log_file.read_text("utf-8")
    assert SECRET not in log_file.read_text("utf-8")


class _Form(BaseModel):
    day: int


@respx.mock
def test_tracebacks_and_answers_are_covered(log_file: Path) -> None:
    link = f"https://uni.example/{SECRET}.ics"
    respx.get(link).mock(side_effect=httpx.ConnectError("offline"))
    api = "https://www.googleapis.com/calendar/v3/x"
    refusal = {"error": {"message": SECRET, "errors": [{"reason": "badRequest", "message": SECRET}]}}
    respx.post(api).mock(return_value=httpx.Response(400, json=refusal))
    log = logging.getLogger("wincal.test")
    with httpx.Client() as client:
        for method, url, error in (("GET", link, NotSent), ("POST", api, ServiceError)):
            with pytest.raises(error) as caught:
                send(client, method, url)
            log.warning("failed", exc_info=caught.value)
    with pytest.raises(ValueError) as invalid:
        _Form.model_validate({"day": SECRET})
    log.warning("Rejected: %s", invalid.value, exc_info=invalid.value)
    text = log_file.read_text("utf-8")
    assert "badRequest" in text
    assert "NotSent" in text
    assert "https://uni.example/***" in text
    assert SECRET not in text
