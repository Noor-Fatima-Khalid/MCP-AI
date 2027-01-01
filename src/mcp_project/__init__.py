"""Calendar MCP server entry point."""


def main() -> None:
    """Load configuration and serve the Calendar MCP server over stdio."""
    from mcp_project.server.app import run_server

    run_server()
