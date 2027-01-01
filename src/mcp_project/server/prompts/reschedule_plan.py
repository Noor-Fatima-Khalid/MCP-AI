"""reschedule_plan prompt."""

from mcp.server.mcpserver import MCPServer

from mcp_project.server.state import AppState
from mcp_project.time_context import clock_instruction, local_now


def register(server: MCPServer[AppState]) -> None:
    """Register the reschedule plan prompt."""

    @server.prompt(
        description="Propose a new time for an existing event without changing it.",
    )
    def reschedule_plan(event_id: str, target_date: str = "") -> str:
        """Ask for a proposed new slot for an existing event.

        Args:
            event_id: Google Calendar event id.
            target_date: Date to move the event to, YYYY-MM-DD. Empty means today.
        """
        day = target_date.strip() or local_now().date().isoformat()
        return (
            f"{clock_instruction()}\n"
            f"Read calendar://events/{event_id}. "
            f"Read calendar://availability/{day}. "
            "Propose a free slot on that date with the same duration as the event. "
            "Describe the proposed move. Do not change the event."
        )
