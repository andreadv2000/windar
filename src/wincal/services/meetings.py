"""Links to online meetings: which addresses the app may open, and finding one in an event's text."""

import re
from urllib.parse import urlsplit

HOSTS = ("meet.google.com", "zoom.us", "teams.microsoft.com", "teams.live.com", "webex.com", "whereby.com")
_LINK = re.compile(r"https://[^\s<>\"')\]]+")
MAX_LINK = 2048


def is_meeting(url: str) -> bool:
    """An https page of a known meeting service (or of a subdomain, as in 'school.zoom.us')."""
    if len(url) > MAX_LINK:
        return False
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").lower()
    except ValueError:
        return False
    if parts.scheme != "https" or parts.username or parts.password:
        return False
    return any(host == known or host.endswith(f".{known}") for known in HOSTS) and len(parts.path) > 1


def find_link(*texts: str | None) -> str | None:
    """The first meeting link in these texts (a place, a description)."""
    for text in texts:
        for match in _LINK.finditer((text or "").replace("&amp;", "&")):
            url = match[0].rstrip(".,;")
            if is_meeting(url):
                return url
    return None
