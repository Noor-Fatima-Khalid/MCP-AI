"""Google Calendar client. The MCP host client in mcp-client.py is separate."""

from mcp_project.client.google_calendar import CalendarClient
from mcp_project.client.errors import CalendarError
from mcp_project.client.models import (
    CalendarEvent,
    CalendarSummary,
    EventDraft,
    EventList,
)

__all__ = [
    "CalendarClient",
    "CalendarError",
    "CalendarEvent",
    "CalendarSummary",
    "EventDraft",
    "EventList",
]
