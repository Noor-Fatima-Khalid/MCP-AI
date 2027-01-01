"""MCP server that exposes the calendar client as tools."""

from __future__ import annotations

import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from mcp.server.lowlevel import NotificationOptions
from mcp.server.mcpserver import MCPServer

from mcp_project.client.google_calendar import CalendarClient
from mcp_project.config import load_settings
from mcp_project.server.notifications import CalendarSubscriptionBus
from mcp_project.server.prompts import register_prompts
from mcp_project.server.resources import register_resources
from mcp_project.server.state import AppState
from mcp_project.server.tools import register_tools
from mcp_project.time_context import clock_instruction


def log(message: str) -> None:
    """Write a debug line to stderr. Stdout is the MCP protocol stream."""
    print(f"[server] {message}", file=sys.stderr, flush=True)


@asynccontextmanager
async def app_lifespan(_server: MCPServer[AppState]) -> AsyncIterator[AppState]:
    """Build one calendar client for the life of the stdio connection."""
    log("connection opened, loading settings")
    settings = load_settings()
    log(f"authorizing Google Calendar for calendar id {settings.calendar_id}")
    calendar = await CalendarClient.connect(settings)
    log("Google Calendar client is ready")
    yield AppState(calendar=calendar)
    log("connection closed")


def create_server() -> MCPServer[AppState]:
    """Create the Calendar MCP server and register its tools, resources, and prompts."""
    server: MCPServer[AppState] = MCPServer(
        "calendar",
        instructions=(
            "Tools, resources, and prompts for the user's Google Calendar "
            "and local working hours. "
            f"{clock_instruction()}"
        ),
        lifespan=app_lifespan,
        subscriptions=CalendarSubscriptionBus(),
    )
    register_tools(server)
    register_resources(server)
    register_prompts(server)
    _enable_list_changed(server)
    return server


def _enable_list_changed(server: MCPServer[AppState]) -> None:
    """Advertise list_changed for clients that predate subscriptions/listen."""
    lowlevel = server._lowlevel_server
    create = lowlevel.create_initialization_options
    options = NotificationOptions(prompts_changed=True, resources_changed=True, tools_changed=True)

    def create_initialization_options(
        notification_options: NotificationOptions | None = None,
        experimental_capabilities: dict[str, dict[str, object]] | None = None,
        extensions: dict[str, dict[str, object]] | None = None,
    ) -> object:
        return create(notification_options or options, experimental_capabilities, extensions)

    lowlevel.create_initialization_options = create_initialization_options  # type: ignore[method-assign]


def run_server() -> None:
    """Serve the calendar tools over stdio."""
    log("process started, serving stdio")
    create_server().run(transport="stdio")


if __name__ == "__main__":
    run_server()