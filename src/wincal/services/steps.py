"""Changes as small steps that can be taken back: running one gives the steps that undo it."""

from dataclasses import dataclass, field
from typing import Any, Literal


@dataclass(frozen=True)
class Step:
    """One write to a service."""

    action: Literal["patch", "delete", "restore", "move", "recreate", "complete", "duration"]
    item_id: str
    """Google: the event's own id, without its calendar."""
    calendar_id: str = ""
    """Google only."""
    body: dict[str, Any] = field(default_factory=dict)
    """patch: the fields to set. move: where to. recreate: the task with its subtasks (or the event).
    duration: its minutes."""
    expect: dict[str, Any] | None = None
    """patch: the values these fields must still have, else someone changed them since."""
    notify: bool = False
    """Google: email the guests."""


Steps = list[Step]
