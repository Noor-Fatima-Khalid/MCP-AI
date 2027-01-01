"""Google Calendar API calls. MCP tools never import this module's dependencies."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Any, NoReturn

from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from mcp_project.client.auth import load_credentials
from mcp_project.client.errors import CalendarError
from mcp_project.client.models import ( CalendarEvent, CalendarSummary, EventDraft, EventList )
from mcp_project.config import Settings

logger = logging.getLogger(__name__)

_MAX_RESULTS_LIMIT = 250


class CalendarClient:
    """Async wrapper around the synchronous Calendar API v3 client."""

    def __init__(self, service: Any, default_calendar_id: str) -> None:
        self._service = service
        self._default_calendar_id = default_calendar_id

    @classmethod
    async def connect(cls, settings: Settings) -> CalendarClient:
        """Authorize and build a client for the configured calendar."""
        credentials = await asyncio.to_thread(load_credentials, settings)
        service = await asyncio.to_thread(_build_service, credentials)
        return cls(service, settings.calendar_id)

    async def list_events(
        self,
        *,
        time_min: str | None = None,
        time_max: str | None = None,
        calendar_id: str | None = None,
        query: str | None = None,
        max_results: int = 25,
    ) -> EventList:
        """List events on one calendar, expanding recurring events into instances."""
        resolved_id = _calendar_id(calendar_id, self._default_calendar_id)
        bounded_results = _max_results(max_results)
        start = _parse_bound(time_min, "time_min")
        end = _parse_bound(time_max, "time_max")
        if start is not None and end is not None and start > end:
            raise CalendarError("time_min must be earlier than or equal to time_max.")
        return await asyncio.to_thread(
            self._list_events_sync,
            resolved_id,
            _format_bound(start),
            _format_bound(end),
            _clean_query(query),
            bounded_results,
        )

    async def list_calendars(self) -> list[CalendarSummary]:
        """List calendars. Not called by the current tools."""
        _unavailable("list_calendars")

    async def get_event(
        self,
        event_id: str,
        *,
        calendar_id: str | None = None,
    ) -> CalendarEvent:
        """Fetch one event by id."""
        if not event_id.strip():
            raise CalendarError("event_id is required.")
        resolved_id = _calendar_id(calendar_id, self._default_calendar_id)
        return await asyncio.to_thread(
            self._get_event_sync,
            resolved_id,
            event_id.strip(),
        )

    async def create_event(
        self,
        draft: EventDraft,
        *,
        calendar_id: str | None = None,
    ) -> CalendarEvent:
        """Insert an event. Invitations are sent when the draft has attendees."""
        resolved_id = _calendar_id(calendar_id, self._default_calendar_id)
        if not draft.summary.strip():
            raise CalendarError("summary is required.")
        return await asyncio.to_thread(self._create_event_sync, resolved_id, draft)

    async def update_event(
        self,
        event_id: str,
        draft: EventDraft,
        *,
        calendar_id: str | None = None,
    ) -> CalendarEvent:
        """Update an event. Not called by the current tools."""
        del event_id, draft, calendar_id
        _unavailable("update_event")

    async def delete_event(
        self,
        event_id: str,
        *,
        calendar_id: str | None = None,
    ) -> None:
        """Delete an event. Not called by the current tools."""
        del event_id, calendar_id
        _unavailable("delete_event")

    def _list_events_sync(
        self,
        calendar_id: str,
        time_min: str | None,
        time_max: str | None,
        query: str | None,
        max_results: int,
    ) -> EventList:
        params: dict[str, Any] = {
            "calendarId": calendar_id,
            "maxResults": max_results,
            "singleEvents": True,
            "orderBy": "startTime",
        }
        if time_min is not None:
            params["timeMin"] = time_min
        if time_max is not None:
            params["timeMax"] = time_max
        if query is not None:
            params["q"] = query

        try:
            response = self._service.events().list(**params).execute()
        except HttpError as exc:
            raise _api_error(exc) from exc

        items = response.get("items", [])
        events: list[CalendarEvent] = []
        if isinstance(items, list):
            for item in items:
                if isinstance(item, dict):
                    event = _parse_event(item)
                    if event is not None:
                        events.append(event)
        return EventList(calendar_id=calendar_id, events=events)

    def _get_event_sync(self, calendar_id: str, event_id: str) -> CalendarEvent:
        try:
            item = (
                self._service.events()
                .get(calendarId=calendar_id, eventId=event_id)
                .execute()
            )
        except HttpError as exc:
            raise _api_error(exc) from exc
        if not isinstance(item, dict):
            raise CalendarError("Google Calendar did not return the event.")
        event = _parse_event(item)
        if event is None:
            raise CalendarError("Google Calendar did not return the event.")
        return event

    def _create_event_sync(self, calendar_id: str, draft: EventDraft) -> CalendarEvent:
        attendees = [email.strip() for email in draft.attendees if email.strip()]
        body: dict[str, Any] = {
            "summary": draft.summary.strip(),
            "start": {"dateTime": draft.start, "timeZone": draft.timezone},
            "end": {"dateTime": draft.end, "timeZone": draft.timezone},
        }
        if draft.description:
            body["description"] = draft.description
        if draft.location:
            body["location"] = draft.location
        if attendees:
            body["attendees"] = [{"email": email} for email in attendees]

        params: dict[str, Any] = {"calendarId": calendar_id, "body": body}
        if attendees:
            params["sendUpdates"] = "all"
        try:
            created = self._service.events().insert(**params).execute()
        except HttpError as exc:
            raise _api_error(exc) from exc
        if not isinstance(created, dict):
            raise CalendarError("Google Calendar did not return the created event.")
        event = _parse_event(created)
        if event is None:
            raise CalendarError("Google Calendar did not return the created event.")
        return event


def _build_service(credentials: Any) -> Any:
    return build("calendar", "v3", credentials=credentials, cache_discovery=False)


def _calendar_id(calendar_id: str | None, default_calendar_id: str) -> str:
    chosen = calendar_id.strip() if calendar_id else ""
    if not chosen:
        chosen = default_calendar_id.strip()
    if not chosen:
        raise CalendarError("A calendar id is required. Set GOOGLE_CALENDAR_ID.")
    return chosen


def _max_results(max_results: int) -> int:
    if max_results < 1 or max_results > _MAX_RESULTS_LIMIT:
        raise CalendarError(f"max_results must be between 1 and {_MAX_RESULTS_LIMIT}.")
    return max_results


def _clean_query(query: str | None) -> str | None:
    if query is None:
        return None
    stripped = query.strip()
    return stripped or None


def _parse_bound(value: str | None, field: str) -> datetime | None:
    if value is None:
        return None
    text = value.strip()
    if not text:
        raise CalendarError(f"{field} must be an ISO 8601 datetime.")
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise CalendarError(f"{field} must be an ISO 8601 datetime.") from exc
    if parsed.tzinfo is None and "T" in text:
        raise CalendarError(f"{field} must include a timezone offset.")
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _format_bound(value: datetime | None) -> str | None:
    if value is None:
        return None
    return value.isoformat()


def _parse_event(item: dict[str, Any]) -> CalendarEvent | None:
    event_id = item.get("id")
    if not isinstance(event_id, str) or not event_id:
        return None
    summary = item.get("summary")
    return CalendarEvent(
        id=event_id,
        summary=summary if isinstance(summary, str) and summary else "(no title)",
        description=_optional_str(item.get("description")),
        location=_optional_str(item.get("location")),
        start=_event_bound(item.get("start")),
        end=_event_bound(item.get("end")),
        status=_optional_str(item.get("status")),
        html_link=_optional_str(item.get("htmlLink")),
    )


def _event_bound(value: Any) -> str:
    if not isinstance(value, dict):
        return ""
    bound = value.get("dateTime") or value.get("date") or ""
    return bound if isinstance(bound, str) else ""


def _optional_str(value: Any) -> str | None:
    if isinstance(value, str) and value:
        return value
    return None


def _api_error(exc: HttpError) -> CalendarError:
    status = getattr(exc.resp, "status", None)
    logger.warning("Google Calendar request failed with status %s", status)
    if status is None:
        return CalendarError("Google Calendar request failed.")
    return CalendarError(f"Google Calendar request failed with status {status}.")


def _unavailable(operation: str) -> NoReturn:
    raise CalendarError(f"Calendar operation '{operation}' is not implemented.")
