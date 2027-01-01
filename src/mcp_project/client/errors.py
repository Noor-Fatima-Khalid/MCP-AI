"""Errors safe to surface to an MCP client."""


class CalendarError(Exception):
    """A calendar or authorization failure with a message that contains no tokens."""
