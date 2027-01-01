"""Register MCP tools."""

from mcp.server.mcpserver import MCPServer
from mcp.server.subscriptions import SubscriptionBus
from mcp.shared.subscriptions import ToolsListChanged

from mcp_project.server.notifications import log_notification
from mcp_project.server.state import AppState
from mcp_project.server.tools.change_working_hours import register as register_change_hours
from mcp_project.server.tools.create_calendar_event import register as register_create_event
from mcp_project.server.tools.list_events import register as register_list_events


def register_tools(server: MCPServer[AppState]) -> None:
    """Attach each tool module to the server."""
    register_list_events(server)
    register_create_event(server)
    register_change_hours(server)


async def notify_list_changed(bus: SubscriptionBus) -> None:
    """Publish notifications/tools/list_changed."""
    log_notification("notification tools/list_changed")
    await bus.publish(ToolsListChanged())
