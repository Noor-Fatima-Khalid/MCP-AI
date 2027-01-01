"""calendar://availability/{date}"""

from __future__ import annotations

import sys
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from mcp.server.mcpserver import Context, MCPServer

from mcp_project.client.errors import CalendarError
from mcp_project.client.google_calendar import CalendarClient
from mcp_project.client.models import CalendarEvent
from mcp_project.server.state import AppState
from mcp_project.server.working_hours import WEEKDAYS, load_schedule


def register(server: MCPServer[AppState]) -> None:
    """Register the daily availability resource."""

    @server.resource(
        "calendar://availability/{date}",
        name="availability",
        description="Free and busy time on one date inside that day's working hours.",
        mime_type="application/json",
    )
    async def read_availability(date: str, ctx: Context) -> dict[str, object]:
        """Return free blocks for a YYYY-MM-DD date."""
        print(f"[server] resource availability date={date}", file=sys.stderr, flush=True)
        try:
            return await _availability(date, _calendar(ctx))
        except (CalendarError, ValueError) as exc:
            print(f"[server] resource availability failed: {exc}", file=sys.stderr, flush=True)
            return {"status": "error", "error": str(exc)}


async def _availability(value: str, calendar: CalendarClient) -> dict[str, object]:
    day = _parse_date(value)
    schedule = load_schedule()
    weekday = WEEKDAYS[day.weekday()]
    hours = schedule.days[weekday]
    zone = ZoneInfo(schedule.timezone)
    if not hours.enabled:
        return {
            "status": "ok",
            "date": day.isoformat(),
            "timezone": schedule.timezone,
            "working": False,
            "window": None,
            "busy": [],
            "free": [],
        }

    window_start = datetime.combine(day, _parse_hhmm(hours.start), tzinfo=zone)
    window_end = datetime.combine(day, _parse_hhmm(hours.end), tzinfo=zone)
    day_start = datetime.combine(day, time.min, tzinfo=zone)
    day_end = day_start + timedelta(days=1)
    listed = await calendar.list_events(
        time_min=day_start.isoformat(),
        time_max=day_end.isoformat(),
        calendar_id="primary",
        max_results=250,
    )
    busy = _busy_blocks(listed.events, window_start, window_end, zone)
    free = _free_blocks(window_start, window_end, busy)
    return {
        "status": "ok",
        "date": day.isoformat(),
        "timezone": schedule.timezone,
        "working": True,
        "window": {"start": window_start.isoformat(), "end": window_end.isoformat()},
        "busy": busy,
        "free": free,
    }


def _parse_date(value: str) -> date:
    text = value.strip()
    try:
        return date.fromisoformat(text)
    except ValueError as exc:
        raise ValueError("date must be YYYY-MM-DD.") from exc


def _parse_hhmm(value: str) -> time:
    parsed = datetime.strptime(value, "%H:%M")
    return parsed.time()


def _busy_blocks(
    events: list[CalendarEvent],
    window_start: datetime,
    window_end: datetime,
    zone: ZoneInfo,
) -> list[dict[str, str]]:
    blocks: list[tuple[datetime, datetime, str]] = []
    for event in events:
        start = _event_time(event.start, window_start, zone, is_end=False)
        end = _event_time(event.end, window_end, zone, is_end=True)
        if start is None or end is None:
            continue
        overlap_start = max(start, window_start)
        overlap_end = min(end, window_end)
        if overlap_start < overlap_end:
            blocks.append((overlap_start, overlap_end, event.summary))
    blocks.sort(key=lambda item: item[0])
    return [
        {"start": start.isoformat(), "end": end.isoformat(), "summary": summary}
        for start, end, summary in blocks
    ]


def _event_time(
    value: str,
    fallback: datetime,
    zone: ZoneInfo,
    *,
    is_end: bool,
) -> datetime | None:
    text = value.strip()
    if not text:
        return None
    if "T" not in text:
        day = date.fromisoformat(text)
        bound = datetime.combine(day, time.min, tzinfo=zone)
        return bound + timedelta(days=1) if is_end else bound
    parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=zone)
    return parsed.astimezone(zone) if parsed.tzinfo else fallback


def _free_blocks(
    window_start: datetime,
    window_end: datetime,
    busy: list[dict[str, str]],
) -> list[dict[str, str]]:
    free = [(window_start, window_end)]
    for block in busy:
        busy_start = datetime.fromisoformat(block["start"])
        busy_end = datetime.fromisoformat(block["end"])
        remaining: list[tuple[datetime, datetime]] = []
        for start, end in free:
            if busy_end <= start or busy_start >= end:
                remaining.append((start, end))
                continue
            if busy_start > start:
                remaining.append((start, busy_start))
            if busy_end < end:
                remaining.append((busy_end, end))
        free = remaining
    return [{"start": start.isoformat(), "end": end.isoformat()} for start, end in free]


def _calendar(ctx: Context) -> CalendarClient:
    state = ctx.request_context.lifespan_context
    if not isinstance(state, AppState):
        raise CalendarError("Calendar client is unavailable.")
    return state.calendar
