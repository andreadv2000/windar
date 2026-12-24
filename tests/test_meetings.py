import pytest

from wincal.services.google_calendar import parse_event
from wincal.services.meetings import find_link, is_meeting


@pytest.mark.parametrize(
    ("url", "known"),
    [
        ("https://meet.google.com/abc-defg-hij", True),
        ("https://school.zoom.us/j/123?pwd=x", True),
        ("https://teams.microsoft.com/l/meetup-join/1", True),
        ("http://meet.google.com/abc", False),
        ("https://meet.google.com", False),
        ("https://evil.example/meet.google.com/abc", False),
        ("https://meet.google.com.evil.example/abc", False),
        ("https://notzoom.us/j/1", False),
        ("https://zoom.us@evil.example/j/1", False),
        ("https://user:pw@zoom.us/j/1", False),
        ("https://zoom.us\\@evil.example/j/1", False),
        ("file:///C:/Windows/System32/calc.exe", False),
        ("https://[bad/j/1", False),
    ],
)
def test_only_known_meeting_services(url: str, known: bool) -> None:
    assert is_meeting(url) is known


def test_links_in_the_place_or_the_notes() -> None:
    assert find_link("Room 1", 'Join: <a href="https://zoom.us/j/1?a=1&amp;b=2">here</a>') == (
        "https://zoom.us/j/1?a=1&b=2"
    )
    assert find_link(None, "see https://example.com/a") is None


def test_an_unknown_conference_is_not_a_link() -> None:
    raw = {
        "id": "e",
        "start": {"date": "2026-12-15"},
        "end": {"date": "2026-12-16"},
        "conferenceData": {"entryPoints": [{"entryPointType": "video", "uri": "https://evil.example/x"}]},
    }
    event = parse_event(raw, "c")
    assert event is not None
    assert (event.meet, event.meeting_link) == (True, None)
