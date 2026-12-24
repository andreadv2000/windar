"""What a calendar service must be able to do. Every service speaks Google Calendar's event format here, so
one CalendarClient holds the logic for all of them: conflicts, series, undo and lost answers."""

from collections.abc import Iterable
from datetime import datetime
from typing import Any, Protocol

type Raw = dict[str, Any]
"""An event or a calendar, as in Google Calendar's API."""
type Busy = dict[str, list[tuple[datetime, datetime]] | None]
"""When people are busy. None: they do not share it."""


NO_ATTACHMENTS = "Files can only be attached to events of Google Calendar."
NO_FREE_BUSY_HERE = "Windar asks when guests are free through Google Calendar only."
NO_MOVE = "Windar cannot move an event to another calendar of this account. Add it there and delete it here."


class EventApi(Protocol):
    keeps_deleted: bool
    """A deleted event can be brought back by its id. If not, `kept` saves what is needed for that."""
    default_alerts: tuple[int, ...] | None
    """Minutes before an event for those that keep the default alert. None: the service has defaults."""
    refuses_doubles: bool
    """`insert` raises AlreadyExists when the key was used before. If not, look before trying again."""

    def calendars(self) -> Iterable[Raw]: ...

    def events(self, calendar_id: str, since: datetime, until: datetime, query: str = "") -> Iterable[Raw]:
        """In order of start, the series as their occurrences."""
        ...

    def get(self, calendar_id: str, event_id: str) -> Raw:
        """`event_id` can also be the key an event was inserted with."""
        ...

    def insert(self, calendar_id: str, body: Raw, *, notify: bool) -> Raw:
        """body["id"] is a key of 32 hex digits. The event may get another id."""
        ...

    def patch(self, calendar_id: str, raw: Raw, body: Raw, *, notify: bool) -> Raw:
        """Change `raw`, the event as just read. Raises Conflict if it changed since."""
        ...

    def delete(self, calendar_id: str, event_id: str, *, notify: bool) -> None: ...

    def move(self, calendar_id: str, event_id: str, destination: str) -> Raw: ...

    def kept(self, calendar_id: str, event_id: str, *, notify: bool) -> Raw | None:
        """What `recreate` needs once this event is deleted. None: it cannot be brought back."""
        ...

    def recreate(self, calendar_id: str, kept: Raw) -> Raw: ...

    def busy(self, emails: list[str], start: datetime, end: datetime) -> Busy: ...

    def close(self) -> None: ...
