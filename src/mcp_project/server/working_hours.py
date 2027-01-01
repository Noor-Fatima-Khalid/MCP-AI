"""Local weekly working hours. This is not stored in Google Calendar."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

WEEKDAYS: tuple[str, ...] = (
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
)
_DEFAULT_PATH = Path("credentials/working_hours.json")
_DEFAULT_TIMEZONE = "Asia/Karachi"
_DEFAULT_START = "09:00"
_DEFAULT_END = "17:00"
_OFF_DAYS = frozenset({"saturday", "sunday"})


@dataclass(frozen=True)
class DayHours:
    """Working window for one weekday."""

    enabled: bool
    start: str
    end: str

    def as_dict(self) -> dict[str, Any]:
        return {"enabled": self.enabled, "start": self.start, "end": self.end}


@dataclass(frozen=True)
class WorkingSchedule:
    """The saved week."""

    timezone: str
    days: dict[str, DayHours]

    def as_dict(self) -> dict[str, Any]:
        return {
            "timezone": self.timezone,
            "days": {name: self.days[name].as_dict() for name in WEEKDAYS},
        }


def default_schedule() -> WorkingSchedule:
    """Monday through Friday, 09:00-17:00 Asia/Karachi. Weekend days are off."""
    days = {
        name: DayHours(
            enabled=name not in _OFF_DAYS,
            start=_DEFAULT_START,
            end=_DEFAULT_END,
        )
        for name in WEEKDAYS
    }
    return WorkingSchedule(timezone=_DEFAULT_TIMEZONE, days=days)


def load_schedule(path: Path | None = None) -> WorkingSchedule:
    """Load the schedule, or the default when the file is missing or unreadable."""
    schedule_path = path or _DEFAULT_PATH
    if not schedule_path.is_file():
        return default_schedule()
    try:
        raw = json.loads(schedule_path.read_text())
    except (OSError, json.JSONDecodeError):
        return default_schedule()
    if not isinstance(raw, dict):
        return default_schedule()
    return _parse_schedule(raw)


def save_schedule(schedule: WorkingSchedule, path: Path | None = None) -> None:
    """Write the schedule as JSON. The credentials directory is gitignored."""
    schedule_path = path or _DEFAULT_PATH
    schedule_path.parent.mkdir(parents=True, exist_ok=True)
    schedule_path.write_text(json.dumps(schedule.as_dict(), indent=2) + "\n")


def update_days(
    days: list[str],
    start: str,
    end: str,
    path: Path | None = None,
) -> WorkingSchedule:
    """Replace the window for the named days and leave every other day unchanged."""
    current = load_schedule(path)
    updated = dict(current.days)
    for name in days:
        updated[name] = DayHours(enabled=True, start=start, end=end)
    schedule = WorkingSchedule(timezone=current.timezone, days=updated)
    save_schedule(schedule, path)
    return schedule


def _parse_schedule(raw: dict[str, Any]) -> WorkingSchedule:
    fallback = default_schedule()
    timezone = raw.get("timezone")
    zone = timezone.strip() if isinstance(timezone, str) and timezone.strip() else fallback.timezone
    stored = raw.get("days")
    if not isinstance(stored, dict):
        return WorkingSchedule(timezone=zone, days=fallback.days)
    days: dict[str, DayHours] = {}
    for name in WEEKDAYS:
        item = stored.get(name)
        if not isinstance(item, dict):
            days[name] = fallback.days[name]
            continue
        enabled = item.get("enabled")
        start = item.get("start")
        end = item.get("end")
        days[name] = DayHours(
            enabled=enabled if isinstance(enabled, bool) else fallback.days[name].enabled,
            start=start if isinstance(start, str) and start else fallback.days[name].start,
            end=end if isinstance(end, str) and end else fallback.days[name].end,
        )
    return WorkingSchedule(timezone=zone, days=days)
