"""Lifespan state shared with MCP tools."""

from __future__ import annotations

from dataclasses import dataclass

from mcp_project.client.google_calendar import CalendarClient


@dataclass(frozen=True)
class AppState:
    """Objects created when the server starts."""

    calendar: CalendarClient
