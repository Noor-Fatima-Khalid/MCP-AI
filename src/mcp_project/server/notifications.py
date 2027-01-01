"""Fan out list_changed and resource-updated notifications to listeners."""

from __future__ import annotations

import asyncio
import sys
from collections.abc import Callable

from mcp.server.subscriptions import InMemorySubscriptionBus
from mcp.shared.subscriptions import ServerEvent

_log_prefix = "[server]"


def log_notification(message: str) -> None:
    """Write a notification line to stderr. Stdout is the MCP stream."""
    print(f"{_log_prefix} {message}", file=sys.stderr, flush=True)


class CalendarSubscriptionBus:
    """In-process bus that announces list changes to the first listener."""

    def __init__(self) -> None:
        self._inner = InMemorySubscriptionBus()
        self._announced = False

    async def publish(self, event: ServerEvent) -> None:
        """Deliver one event to current listeners."""
        await self._inner.publish(event)

    def subscribe(self, listener: Callable[[ServerEvent], None]) -> Callable[[], None]:
        """Register a listener and announce the current lists once."""
        unsubscribe = self._inner.subscribe(listener)
        if not self._announced:
            self._announced = True
            try:
                loop = asyncio.get_running_loop()
            except RuntimeError:
                return unsubscribe
            loop.create_task(self._announce())
        return unsubscribe

    async def _announce(self) -> None:
        from mcp_project.server.prompts import notify_list_changed as notify_prompts
        from mcp_project.server.resources import notify_list_changed as notify_resources
        from mcp_project.server.tools import notify_list_changed as notify_tools

        try:
            await notify_tools(self)
            await notify_prompts(self)
            await notify_resources(self)
        except Exception as exc:
            log_notification(f"list_changed announcement failed: {type(exc).__name__}: {exc}")
            raise
