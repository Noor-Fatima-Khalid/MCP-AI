"""Calendar values passed between the client and MCP tools."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class CalendarSummary:
    """A calendar the authorized user can access."""

    id: str
    summary: str
    primary: bool
    time_zone: str | None


@dataclass(frozen=True)
class CalendarEvent:
    """One event, already detached from the Google API payload."""

    id: str
    summary: str
    description: str | None
    location: str | None
    start: str
    end: str
    status: str | None
    html_link: str | None

    def as_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable copy of this event."""
        return asdict(self)


@dataclass(frozen=True)
class EventDraft:
    """Fields for creating or updating an event."""

    summary: str
    start: str
    end: str
    description: str | None = None
    location: str | None = None
    timezone: str = "Asia/Karachi"
    attendees: tuple[str, ...] = ()


@dataclass(frozen=True)
class EventList:
    """Events returned for one calendar query."""

    calendar_id: str
    events: list[CalendarEvent]
