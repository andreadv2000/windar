"""SQLite cache: the last snapshot (for offline start-up) and the changes waiting to be sent."""

import logging
import sqlite3
import threading
import uuid
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from .changes import Change
from .models import Snapshot

log = logging.getLogger(__name__)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS snapshot (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    payload TEXT NOT NULL,
    range_start TEXT NOT NULL,
    range_end TEXT NOT NULL,
    fetched_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS pending_change (
    place INTEGER PRIMARY KEY AUTOINCREMENT,
    payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS problem (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    text TEXT NOT NULL
);
"""


@dataclass(frozen=True)
class CachedSnapshot:
    snapshot: Snapshot
    range_start: date
    range_end: date
    fetched_at: datetime

    def covers(self, start: date, end: date) -> bool:
        return self.range_start <= start and end <= self.range_end


class Cache:
    def __init__(self, path: Path | str) -> None:
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._lock = threading.Lock()
        with self._lock, self._db:
            self._db.executescript(_SCHEMA)
            self._take_old_toggles()

    def _take_old_toggles(self) -> None:
        """Versions up to 0.1 queued only completed tasks, in a table of their own."""
        old = "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'pending_toggle'"
        if self._db.execute(old).fetchone() is None:
            return
        rows = self._db.execute("SELECT task_id, completed FROM pending_toggle ORDER BY queued_at").fetchall()
        for task_id, completed in rows:
            change = Change(
                kind="complete_task", key=uuid.uuid4().hex, item_id=task_id, completed=bool(completed)
            )
            self._db.execute("INSERT INTO pending_change (payload) VALUES (?)", (change.to_json(),))
        self._db.execute("DROP TABLE pending_toggle")

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def save_snapshot(self, snapshot: Snapshot, start: date, end: date, fetched_at: datetime) -> None:
        with self._lock, self._db:
            self._db.execute(
                "INSERT OR REPLACE INTO snapshot VALUES (1, ?, ?, ?, ?)",
                (snapshot.model_dump_json(), start.isoformat(), end.isoformat(), fetched_at.isoformat()),
            )

    def load_snapshot(self) -> CachedSnapshot | None:
        with self._lock:
            row = self._db.execute(
                "SELECT payload, range_start, range_end, fetched_at FROM snapshot WHERE id = 1"
            ).fetchone()
        if row is None:
            return None
        payload, start, end, fetched = row
        try:
            return CachedSnapshot(
                snapshot=Snapshot.model_validate_json(payload),
                range_start=date.fromisoformat(start),
                range_end=date.fromisoformat(end),
                fetched_at=datetime.fromisoformat(fetched),
            )
        except ValueError:  # e.g. written by an older version; pydantic's ValidationError is a ValueError
            log.warning("Discarding an unreadable cached snapshot", exc_info=True)
            with self._lock, self._db:
                self._db.execute("DELETE FROM snapshot")
            return None

    # ---- changes waiting to be sent, in order ------------------------------------------------------

    def add_change(self, change: Change) -> int:
        """Queue a change. Returns its place."""
        with self._lock, self._db:
            cursor = self._db.execute("INSERT INTO pending_change (payload) VALUES (?)", (change.to_json(),))
            return int(cursor.lastrowid or 0)

    def set_change(self, place: int, change: Change | None) -> None:
        """Put another change in this place, or none."""
        with self._lock, self._db:
            if change is None:
                self._db.execute("DELETE FROM pending_change WHERE place = ?", (place,))
            else:
                self._db.execute(
                    "INSERT OR REPLACE INTO pending_change VALUES (?, ?)", (place, change.to_json())
                )

    def changes(self) -> dict[int, Change]:
        with self._lock:
            rows = self._db.execute("SELECT place, payload FROM pending_change ORDER BY place").fetchall()
        found: dict[int, Change] = {}
        for place, payload in rows:
            try:
                found[place] = Change.model_validate_json(payload)
            except ValueError:  # written by another version
                log.exception("Dropping a queued change that cannot be read")
                self.set_change(place, None)
                self.add_problem("A change made offline could not be read and was not saved.")
        return found

    # ---- what went wrong with them ------------------------------------------------------------------

    def add_problem(self, text: str) -> None:
        with self._lock, self._db:
            self._db.execute("INSERT INTO problem (text) VALUES (?)", (text,))

    def problems(self) -> list[str]:
        with self._lock:
            return [text for (text,) in self._db.execute("SELECT text FROM problem ORDER BY id")]

    def clear_problems(self) -> None:
        with self._lock, self._db:
            self._db.execute("DELETE FROM problem")
