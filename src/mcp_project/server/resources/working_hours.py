"""calendar://working_hours"""

import sys

from mcp.server.mcpserver import MCPServer

from mcp_project.server.state import AppState
from mcp_project.server.working_hours import load_schedule


def register(server: MCPServer[AppState]) -> None:
    """Register the static working-hours resource."""

    @server.resource(
        "calendar://working_hours",
        name="working_hours",
        description="The local weekly working schedule.",
        mime_type="application/json",
    )
    def read_working_hours() -> dict[str, object]:
        """Return the saved weekly schedule. This resource does not call Google."""
        print("[server] resource working_hours", file=sys.stderr, flush=True)
        schedule = load_schedule()
        return {"status": "ok", **schedule.as_dict()}
