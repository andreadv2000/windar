"""The id of every calendar and event says whose it is. Those of the first Google account are Google's own
ids; the others start with their account's id: "google-2:<id>", "microsoft-1:<id>", "icloud-1:<id>"."""

import re

FIRST = "google"
"""The id of the first Google account."""
_PREFIX = re.compile(r"((?:google|microsoft|icloud)-\d+):")


def account_id_of(calendar_or_event_id: str) -> str:
    found = _PREFIX.match(calendar_or_event_id)
    return found[1] if found else FIRST
