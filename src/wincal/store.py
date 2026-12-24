"""Small JSON files beside config.toml: event templates and the length of tasks."""

import json
import logging
import threading
import uuid
from pathlib import Path
from typing import Any

from .models import EventTemplate
from .services.errors import ServiceError
from .services.http import parse_each

log = logging.getLogger(__name__)

MAX_TEMPLATES = 50
MAX_DURATIONS = 2000


def read_json(path: Path) -> Any:  # noqa: ANN401 (JSON)
    """None when there is no file, or it cannot be read."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        log.warning("%s cannot be read", path.name, exc_info=True)
        return None


def write_json(path: Path, value: object) -> None:
    """Whole or not at all: a crash never leaves half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    draft = path.with_suffix(".tmp")
    draft.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    draft.replace(path)


class TemplateStore:
    def __init__(self, path: Path) -> None:
        self._path = path
        self._lock = threading.Lock()

    def all(self) -> list[EventTemplate]:
        raw = read_json(self._path)
        return parse_each(raw if isinstance(raw, list) else [], EventTemplate.model_validate, "template")

    def save(self, template: EventTemplate) -> list[EventTemplate]:
        """Add it, or replace the one with the same name. Returns all of them."""
        with self._lock:
            others = [t for t in self.all() if t.name.casefold() != template.name.casefold()]
            if len(others) >= MAX_TEMPLATES:
                raise ServiceError("There are too many templates: delete one first.")
            return self._write([*others, template.model_copy(update={"id": uuid.uuid4().hex})])

    def delete(self, template_id: str) -> list[EventTemplate]:
        with self._lock:
            return self._write([t for t in self.all() if t.id != template_id])

    def _write(self, templates: list[EventTemplate]) -> list[EventTemplate]:
        templates = sorted(templates, key=lambda t: t.name.casefold())
        write_json(self._path, [t.model_dump(mode="json", by_alias=True) for t in templates])
        return templates


class DurationStore:
    """How long tasks take, by their id, when Todoist does not keep it."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._lock = threading.Lock()
        raw = read_json(path)
        self._minutes: dict[str, int] = (
            {str(k): v for k, v in raw.items() if isinstance(v, int) and v > 0}
            if isinstance(raw, dict)
            else {}
        )

    def get(self, task_id: str) -> int | None:
        return self._minutes.get(task_id)

    def set(self, task_id: str, minutes: int | None) -> None:
        with self._lock:
            if self._minutes.get(task_id) == minutes:
                return
            self._minutes.pop(task_id, None)
            if minutes:
                self._minutes[task_id] = minutes
            while len(self._minutes) > MAX_DURATIONS:  # the oldest go first
                del self._minutes[next(iter(self._minutes))]
            write_json(self._path, self._minutes)
