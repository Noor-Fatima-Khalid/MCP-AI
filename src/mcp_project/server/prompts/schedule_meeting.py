"""schedule_meeting prompt."""

from mcp.server.mcpserver import MCPServer

from mcp_project.server.state import AppState
from mcp_project.time_context import clock_instruction


def register(server: MCPServer[AppState]) -> None:
    """Register the schedule meeting prompt."""

    @server.prompt(
        description="Find a free slot and create a meeting.",
    )
    def schedule_meeting(title: str, duration_minutes: int, attendees: str = "") -> str:
        """Ask the model to schedule a meeting inside working hours.

        Args:
            title: Event title.
            duration_minutes: Length of the meeting in minutes.
            attendees: Optional comma-separated email addresses to invite.
        """
        guests = attendees.strip()
        invite = f" Invite these attendees: {guests}." if guests else ""
        return (
            f"{clock_instruction()}\n"
            f"Schedule a meeting titled {title!r} lasting {duration_minutes} minutes."
            f"{invite} "
            "Read calendar://availability/{date} for the chosen day, pick a free block "
            "that fits the duration, then call create_calendar_event with ISO 8601 "
            "start_time and end_time in the local timezone."
        )
