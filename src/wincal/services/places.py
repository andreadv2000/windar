"""Location search with OpenStreetMap Nominatim (https://nominatim.org/release-docs/latest/api/Search/).

The usage policy asks for an identifying User-Agent, at most one request per second and no
search-as-you-type: the widget searches only when the user presses the search button.
"""

import threading
import time
from typing import Any

import httpx

from ..models import Place
from .http import TIMEOUT, send

SEARCH_URL = "https://nominatim.openstreetmap.org/search"
USER_AGENT = "Windar/0.1 (desktop calendar widget)"
MIN_INTERVAL_S = 1.0
MAX_RESULTS = 6


def parse_place(raw: dict[str, Any]) -> Place | None:
    address = str(raw.get("display_name") or "").strip()
    if not address:
        return None
    name = str(raw.get("name") or "").strip() or address.split(",")[0]
    return Place(name=name, address=address)


class PlaceSearch:
    def __init__(self, http: httpx.Client | None = None) -> None:
        self._http = http or httpx.Client(timeout=TIMEOUT, headers={"User-Agent": USER_AGENT})
        self._lock = threading.Lock()
        self._last = 0.0

    def close_connection(self) -> None:
        self._http.close()

    def search(self, query: str, language: str = "en") -> list[Place]:
        query = query.strip()
        if not query:
            return []
        with self._lock:  # one request at a time, spaced as the usage policy asks
            wait = self._last + MIN_INTERVAL_S - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            try:
                response = send(
                    self._http,
                    "GET",
                    SEARCH_URL,
                    params={"q": query, "format": "jsonv2", "limit": MAX_RESULTS},
                    headers={"Accept-Language": language},
                )
            finally:
                self._last = time.monotonic()
        try:
            items = response.json()
        except ValueError:
            return []
        if not isinstance(items, list):
            return []
        places: list[Place] = []
        for item in items:
            place = parse_place(item) if isinstance(item, dict) else None
            if place and place not in places:
                places.append(place)
        return places
