"""calendar://events/{event_id}"""

import sys

from mcp.server.mcpserver import Context, MCPServer

from mcp_project.client.errors import CalendarError
from mcp_project.client.google_calendar import CalendarClient
from mcp_project.server.state import AppState


def register(server: MCPServer[AppState]) -> None:
    """Register the single-event resource."""

    @server.resource(
        "calendar://events/{event_id}",
        name="event",
        description="One event from the primary Google Calendar.",
        mime_type="application/json",
    )
    async def read_event(event_id: str, ctx: Context) -> dict[str, object]:
        """Return the event identified by event_id."""
        print(f"[server] resource event event_id={event_id}", file=sys.stderr, flush=True)
        try:
            event = await _calendar(ctx).get_event(event_id, calendar_id="primary")
        except CalendarError as exc:
            print(f"[server] resource event failed: {exc}", file=sys.stderr, flush=True)
            return {"status": "error", "error": str(exc)}
        return {"status": "ok", **event.as_dict()}


def _calendar(ctx: Context) -> CalendarClient:
    state = ctx.request_context.lifespan_context
    if not isinstance(state, AppState):
        raise CalendarError("Calendar client is unavailable.")
    return state.calendar
