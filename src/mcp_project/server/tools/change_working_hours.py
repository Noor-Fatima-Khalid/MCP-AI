"""Change working hours for selected weekdays."""

import re
import sys

from mcp.server.mcpserver import Context, MCPServer
from mcp_types import ToolAnnotations

from mcp_project.server.resources import notify_hours_changed

from mcp_project.server.state import AppState
from mcp_project.server.working_hours import WEEKDAYS, update_days

_TIME = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def register(server: MCPServer[AppState]) -> None:
    """Register the change_working_hours tool."""

    @server.tool(
        name="change_working_hours",
        description=(
            "Change working hours for selected weekdays. "
            "Other days stay as they are. Times are HH:MM in 24-hour form."
        ),
        annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False),
    )
    async def change_working_hours(
        ctx: Context,
        days: list[str],
        start_time: str,
        end_time: str,
    ) -> dict[str, object]:
        """Update the working window for the named days.

        Args:
            days: Weekday names, such as monday or friday. At least one is required.
            start_time: Window start as HH:MM.
            end_time: Window end as HH:MM. Must be later than start_time.
        """
        print(
            "[server] change_working_hours "
            f"days={days} start_time={start_time} end_time={end_time}",
            file=sys.stderr,
            flush=True,
        )
        try:
            selected = _days(days)
            start = _clock(start_time, "start_time")
            end = _clock(end_time, "end_time")
            if start >= end:
                raise ValueError("end_time must be later than start_time.")
            schedule = update_days(selected, start, end)
            try:
                await notify_hours_changed(ctx, selected)
            except Exception as exc:
                print(
                    f"[server] change_working_hours notification failed: {exc}",
                    file=sys.stderr,
                    flush=True,
                )
        except ValueError as exc:
            print(f"[server] change_working_hours failed: {exc}", file=sys.stderr, flush=True)
            return {"status": "error", "error": str(exc)}
        print("[server] change_working_hours updated", file=sys.stderr, flush=True)
        return {"status": "updated", "working_hours": schedule.as_dict()}


def _days(days: list[str]) -> list[str]:
    if not days:
        raise ValueError("Select at least one day.")
    selected: list[str] = []
    for raw in days:
        name = raw.strip().lower()
        if name not in WEEKDAYS:
            raise ValueError(f"days must be weekday names, got {raw!r}.")
        if name not in selected:
            selected.append(name)
    return selected


def _clock(value: str, field: str) -> str:
    text = value.strip()
    if _TIME.fullmatch(text) is None:
        raise ValueError(f"{field} must be HH:MM in 24-hour time.")
    return text
