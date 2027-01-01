"""MCP prompts for briefing, scheduling, and rescheduling."""

from mcp.server.mcpserver import MCPServer
from mcp.server.subscriptions import SubscriptionBus
from mcp.shared.subscriptions import PromptsListChanged

from mcp_project.server.notifications import log_notification
from mcp_project.server.prompts.daily_briefing import register as register_daily_briefing
from mcp_project.server.prompts.reschedule_plan import register as register_reschedule_plan
from mcp_project.server.prompts.schedule_meeting import register as register_schedule_meeting
from mcp_project.server.state import AppState


def register_prompts(server: MCPServer[AppState]) -> None:
    """Attach each prompt module to the server."""
    register_daily_briefing(server)
    register_schedule_meeting(server)
    register_reschedule_plan(server)


async def notify_list_changed(bus: SubscriptionBus) -> None:
    """Publish notifications/prompts/list_changed."""
    log_notification("notification prompts/list_changed")
    await bus.publish(PromptsListChanged())
