"""daily_briefing prompt."""

from mcp.server.mcpserver import MCPServer

from mcp_project.server.state import AppState
from mcp_project.time_context import clock_instruction, local_now


def register(server: MCPServer[AppState]) -> None:
    """Register the daily briefing prompt."""

    @server.prompt(
        description="Summarize one day's working window, events, and free time.",
    )
    def daily_briefing(date: str = "") -> str:
        """Ask for a briefing of one calendar day.

        Args:
            date: Calendar date in YYYY-MM-DD. Leave empty to use today.
        """
        chosen = date.strip() or local_now().date().isoformat()
        return (
            f"{clock_instruction()}\n"
            f"Prepare a daily briefing for {chosen}. "
            f"Read the resource calendar://availability/{chosen} and summarize "
            "the working window, the busy events, and the free time."
        )
