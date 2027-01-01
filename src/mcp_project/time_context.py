"""Local clock values used when a request says today, tomorrow, or this week."""

from __future__ import annotations

from datetime import datetime, timedelta


def local_now() -> datetime:
    """Return the current time in the machine's local timezone."""
    return datetime.now().astimezone()


def this_week(now: datetime | None = None) -> tuple[datetime, datetime]:
    """Return Monday 00:00 local through the following Monday, exclusive."""
    current = now or local_now()
    start = (current - timedelta(days=current.weekday())).replace(
        hour=0,
        minute=0,
        second=0,
        microsecond=0,
    )
    return start, start + timedelta(days=7)


def clock_instruction() -> str:
    """Describe the current date so a model can resolve relative calendar phrases."""
    now = local_now()
    week_start, week_end = this_week(now)
    tomorrow = now + timedelta(days=1)
    return (
        f"The current local time is {now.isoformat()} ({now:%A, %d %B %Y}). "
        f"Tomorrow is {tomorrow:%A, %d %B %Y}. "
        "This week is Monday through Sunday: "
        f"time_min {week_start.isoformat()} inclusive, "
        f"time_max {week_end.isoformat()} exclusive. "
        "Use these values for today, tomorrow, and this week. "
        "Always pass time_min and time_max as ISO 8601 datetimes with this timezone offset."
    )
