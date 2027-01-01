"""MCP resources for events, availability, and working hours."""

from datetime import timedelta

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.subscriptions import SubscriptionBus
from mcp.shared.subscriptions import ResourcesListChanged

from mcp_project.server.notifications import log_notification
from mcp_project.server.resources.availability import register as register_availability
from mcp_project.server.resources.events import register as register_events
from mcp_project.server.resources.working_hours import register as register_working_hours
from mcp_project.server.state import AppState
from mcp_project.server.working_hours import WEEKDAYS
from mcp_project.time_context import this_week

WORKING_HOURS_URI = "calendar://working_hours"


def register_resources(server: MCPServer[AppState]) -> None:
    """Attach each resource module to the server."""
    register_events(server)
    register_availability(server)
    register_working_hours(server)


def event_uri(event_id: str) -> str:
    """URI for one calendar event."""
    return f"calendar://events/{event_id}"


def availability_uri(day: str) -> str:
    """URI for one day's free and busy blocks."""
    return f"calendar://availability/{day}"


def hours_changed_uris(weekdays: list[str]) -> list[str]:
    """Working-hours URI plus this week's availability URIs for the named days."""
    selected = set(weekdays)
    uris = [WORKING_HOURS_URI]
    start, end = this_week()
    day = start
    while day < end:
        if WEEKDAYS[day.weekday()] in selected:
            uris.append(availability_uri(day.date().isoformat()))
        day += timedelta(days=1)
    return uris


async def notify_list_changed(bus: SubscriptionBus) -> None:
    """Publish notifications/resources/list_changed."""
    log_notification("notification resources/list_changed")
    await bus.publish(ResourcesListChanged())


async def notify_updated(ctx: Context, uri: str) -> None:
    """Publish notifications/resources/updated for one URI."""
    log_notification(f"notification resources/updated uri={uri}")
    await ctx.notify_resource_updated(uri)
    await ctx.request_context.session.send_resource_updated(uri)


async def notify_hours_changed(ctx: Context, weekdays: list[str]) -> None:
    """Tell listeners that working hours, and this week's availability, changed."""
    for uri in hours_changed_uris(weekdays):
        await notify_updated(ctx, uri)


async def notify_event_created(ctx: Context, event_id: str, day: str) -> None:
    """Tell listeners that a new event and that day's availability changed."""
    await notify_updated(ctx, event_uri(event_id))
    await notify_updated(ctx, availability_uri(day))

