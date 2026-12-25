"""Which calendars, Todoist projects and sections the widget shows: a choice kept on this PC only.

Keys: "google:<calendarId>", "todoist:project:<id>", "todoist:section:<id>", "ics:<feedId>",
"github:<owner>/<name>", "github-kind:<milestones, reviews or releases>".
Only explicit choices are stored; anything else uses its default (Google: the calendars checked in
Google Calendar; GitHub: only what was chosen; everything else: shown).
"""

import json
import logging
import threading
from pathlib import Path

log = logging.getLogger(__name__)


def google_key(calendar_id: str) -> str:
    return f"google:{calendar_id}"


def project_key(project_id: str) -> str:
    return f"todoist:project:{project_id}"


def section_key(section_id: str) -> str:
    return f"todoist:section:{section_id}"


def ics_key(calendar_id: str) -> str:
    """For the widget's iCal calendar id ("ics:<feedId>"), which is already its key."""
    return calendar_id


class Visibility:
    def __init__(self, path: Path) -> None:
        self._path = path
        self._lock = threading.Lock()
        self._choices = self._read()

    def _read(self) -> dict[str, bool]:
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        except (OSError, ValueError):
            log.warning("Ignoring unreadable %s", self._path, exc_info=True)
            return {}
        if not isinstance(data, dict):
            return {}
        return {str(k): v for k, v in data.items() if isinstance(v, bool)}

    def shown(self, key: str, default: bool = True) -> bool:
        with self._lock:
            return self._choices.get(key, default)

    def set(self, key: str, shown: bool) -> None:
        with self._lock:
            self._choices[key] = shown
            self._save()

    def chosen(self, prefix: str) -> list[str]:
        """The keys with this start that the user turned on or off, in order."""
        with self._lock:
            return sorted(key for key in self._choices if key.startswith(prefix))

    def forget(self, key: str) -> None:
        """Drop a choice, e.g. for a removed calendar link."""
        with self._lock:
            if self._choices.pop(key, None) is not None:
                self._save()

    def _save(self) -> None:
        """Called with the lock held. Writes a temporary file first: never leaves a half-written one."""
        tmp = self._path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._choices, indent=2, sort_keys=True), encoding="utf-8")
        tmp.replace(self._path)
