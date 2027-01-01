"""Read events from the calendar owned by the server lifespan."""

import sys
from typing import Annotated

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import ToolAnnotations
from pydantic import BaseModel, Field

from mcp_project.client.errors import CalendarError
from mcp_project.client.google_calendar import CalendarClient
from mcp_project.server.state import AppState
from mcp_project.time_context import clock_instruction, local_now


class EventPayload(BaseModel):
    """One event returned to the MCP client."""

    id: str
    summary: str
    description: str | None
    location: str | None
    start: str
    end: str
    status: str | None
    html_link: str | None


class ListEventsResult(BaseModel):
    """Structured result for list_events."""

    calendar_id: str
    current_time: str
    events: list[EventPayload]


def register(server: MCPServer[AppState]) -> None:
    """Register the list_events tool."""

    @server.tool(
        description=(
            "List events on a Google Calendar between time_min and time_max. "
            "Both bounds are ISO 8601 datetimes with a timezone offset. "
            f"{clock_instruction()}"
        ),
        annotations=ToolAnnotations(read_only_hint=True, open_world_hint=True),
    )
    async def list_events(
        ctx: Context,
        time_min: Annotated[
            str | None,
            Field(description="Inclusive range start, ISO 8601. Omit for no lower bound."),
        ] = None,
        time_max: Annotated[
            str | None,
            Field(description="Exclusive range end, ISO 8601. Omit for no upper bound."),
        ] = None,
        calendar_id: Annotated[
            str | None,
            Field(description="Calendar id. Omit to use the configured default calendar."),
        ] = None,
        query: Annotated[
            str | None,
            Field(description="Free-text filter matched against event fields."),
        ] = None,
        max_results: Annotated[
            int,
            Field(ge=1, le=250, description="Maximum number of events to return."),
        ] = 25,
    ) -> ListEventsResult:
        """List events on a Google Calendar between optional time bounds."""
        print(
            "[server] list_events "
            f"calendar_id={calendar_id or 'default'} "
            f"time_min={time_min} time_max={time_max} query={query} max_results={max_results}",
            file=sys.stderr,
            flush=True,
        )
        try:
            result = await _calendar(ctx).list_events(
                time_min=time_min,
                time_max=time_max,
                calendar_id=calendar_id,
                query=query,
                max_results=max_results,
            )
        except CalendarError as exc:
            print(f"[server] list_events failed: {exc}", file=sys.stderr, flush=True)
            raise ToolError(str(exc)) from exc

        print(
            f"[server] list_events returned {len(result.events)} event(s)",
            file=sys.stderr,
            flush=True,
        )
        return ListEventsResult(
            calendar_id=result.calendar_id,
            current_time=local_now().isoformat(),
            events=[EventPayload.model_validate(event.as_dict()) for event in result.events],
        )


def _calendar(ctx: Context) -> CalendarClient:
    state = ctx.request_context.lifespan_context
    if not isinstance(state, AppState):
        raise ToolError("Calendar client is unavailable.")
    return state.calendar
