"""Create one event on the primary Google Calendar."""

import sys
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from googleapiclient.errors import HttpError
from mcp.server.mcpserver import Context, MCPServer
from mcp_types import ToolAnnotations

from mcp_project.client.errors import CalendarError
from mcp_project.client.google_calendar import CalendarClient
from mcp_project.client.models import EventDraft
from mcp_project.server.resources import notify_event_created
from mcp_project.server.state import AppState
from mcp_project.time_context import clock_instruction


def register(server: MCPServer[AppState]) -> None:
    """Register the create_calendar_event tool."""

    @server.tool(
        name="create_calendar_event",
        description=(
            "Create an event on the primary Google Calendar. "
            "start_time and end_time are ISO 8601 datetimes. "
            f"{clock_instruction()}"
        ),
        annotations=ToolAnnotations(
            read_only_hint=False,
            destructive_hint=False,
            open_world_hint=True,
        ),
    )
    async def create_calendar_event(
        ctx: Context,
        summary: str,
        start_time: str,
        end_time: str,
        description: str = "",
        location: str = "",
        timezone: str = "Asia/Karachi",
        attendees: list[str] | None = None,
    ) -> dict[str, str]:
        """Create an event on the primary Google Calendar.

        Args:
            summary: Title shown on the calendar.
            start_time: Event start as an ISO 8601 datetime, such as 2026-12-19T12:00:00.
            end_time: Event end as an ISO 8601 datetime. Must be later than start_time.
            description: Optional longer note stored on the event.
            location: Optional place name or address.
            timezone: IANA timezone used for the start and end, default Asia/Karachi.
            attendees: Email addresses to invite. Invitations are sent when this list is not empty.
        """
        print(
            "[server] create_calendar_event "
            f"summary={summary!r} start_time={start_time} end_time={end_time} "
            f"timezone={timezone} attendees={len(attendees or [])}",
            file=sys.stderr,
            flush=True,
        )
        try:
            draft = _draft(
                summary=summary,
                start_time=start_time,
                end_time=end_time,
                description=description,
                location=location,
                timezone=timezone,
                attendees=attendees,
            )
            event = await _calendar(ctx).create_event(draft, calendar_id="primary")
        except (ValueError, CalendarError) as exc:
            print(f"[server] create_calendar_event failed: {exc}", file=sys.stderr, flush=True)
            return {"status": "error", "error": str(exc)}
        except HttpError as exc:
            status = getattr(exc.resp, "status", None)
            message = f"Google Calendar request failed with status {status}."
            print(f"[server] create_calendar_event failed: {message}", file=sys.stderr, flush=True)
            return {"status": "error", "error": message}

        print(
            f"[server] create_calendar_event created event_id={event.id}",
            file=sys.stderr,
            flush=True,
        )
        try:
            await notify_event_created(ctx, event.id, _parse_iso(start_time, "start_time").date().isoformat())
        except Exception as exc:
            print(
                f"[server] create_calendar_event notification failed: {exc}",
                file=sys.stderr,
                flush=True,
            )
        return {
            "status": "created",
            "event_id": event.id,
            "html_link": event.html_link or "",
        }


def _draft(
    *,
    summary: str,
    start_time: str,
    end_time: str,
    description: str,
    location: str,
    timezone: str,
    attendees: list[str] | None,
) -> EventDraft:
    title = summary.strip()
    if not title:
        raise ValueError("summary is required.")
    zone = timezone.strip()
    if not zone:
        raise ValueError("timezone is required.")
    try:
        ZoneInfo(zone)
    except ZoneInfoNotFoundError as exc:
        raise ValueError("timezone must be an IANA name such as Asia/Karachi.") from exc

    start = _parse_iso(start_time, "start_time")
    end = _parse_iso(end_time, "end_time")
    if (start.tzinfo is None) != (end.tzinfo is None):
        raise ValueError("start_time and end_time must both include a timezone offset, or neither.")
    if start >= end:
        raise ValueError("end_time must be later than start_time.")

    guests = _attendees(attendees)
    return EventDraft(
        summary=title,
        start=start_time.strip(),
        end=end_time.strip(),
        description=description.strip() or None,
        location=location.strip() or None,
        timezone=zone,
        attendees=tuple(guests),
    )


def _parse_iso(value: str, field: str) -> datetime:
    text = value.strip()
    if not text:
        raise ValueError(f"{field} must be an ISO 8601 datetime.")
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{field} must be an ISO 8601 datetime.") from exc


def _attendees(attendees: list[str] | None) -> list[str]:
    if not attendees:
        return []
    guests: list[str] = []
    for raw in attendees:
        email = raw.strip()
        if not email:
            continue
        if "@" not in email or email.startswith("@") or email.endswith("@"):
            raise ValueError(f"attendees must be email addresses, got {email!r}.")
        if email not in guests:
            guests.append(email)
    return guests


def _calendar(ctx: Context) -> CalendarClient:
    state = ctx.request_context.lifespan_context
    if not isinstance(state, AppState):
        raise CalendarError("Calendar client is unavailable.")
    return state.calendar
