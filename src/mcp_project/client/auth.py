"""Installed-app OAuth for Google Calendar.

Credentials objects stay inside the client layer. This module never logs
access tokens, refresh tokens, or authorization codes.
"""

from __future__ import annotations

import logging
import sys
import webbrowser
from contextlib import redirect_stdout
from pathlib import Path

from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

from mcp_project.client.errors import CalendarError
from mcp_project.config import Settings

def _log(message: str) -> None:
    print(f"[server] {message}", file=sys.stderr, flush=True)


def load_credentials(settings: Settings) -> Credentials:
    """Reuse a saved token, refresh it, or run the local consent flow."""
    credentials = _read_saved_credentials(settings)
    if credentials is not None and credentials.valid:
        _log("using the saved Google Calendar token")
        return credentials

    if credentials is not None and credentials.expired and credentials.refresh_token:
        _log("refreshing the saved Google Calendar token")
        credentials = _refresh(credentials)
    else:
        _log("no usable Google Calendar token, starting authorization")
        credentials = _authorize(settings)

    _write_token(settings.token_path, credentials)
    return credentials


def _read_saved_credentials(settings: Settings) -> Credentials | None:
    if not settings.token_path.is_file():
        return None
    try:
        return Credentials.from_authorized_user_file(
            str(settings.token_path),
            list(settings.scopes),
        )
    except (OSError, ValueError) as exc:
        raise CalendarError(
            "Saved Google Calendar authorization could not be read."
        ) from exc


def _refresh(credentials: Credentials) -> Credentials:
    try:
        credentials.refresh(Request())
    except RefreshError as exc:
        raise CalendarError(
            "Google Calendar authorization expired. Authorize the application again."
        ) from exc
    return credentials


def _authorize(settings: Settings) -> Credentials:
    if not settings.credentials_path.is_file():
        raise CalendarError(
            "Google OAuth client secrets file was not found. Set GOOGLE_CREDENTIALS_PATH."
        )
    try:
        flow = InstalledAppFlow.from_client_secrets_file(
            str(settings.credentials_path),
            list(settings.scopes),
        )
    except (OSError, ValueError) as exc:
        raise CalendarError(
            "Google OAuth client secrets file could not be read."
        ) from exc

    browser_available = _can_open_browser()
    if browser_available:
        print("Opening a browser to authorize Google Calendar access.", file=sys.stderr)
    else:
        print(
            "No browser found. Open this URL to authorize Google Calendar:",
            file=sys.stderr,
        )
    oauth_logger = logging.getLogger("google_auth_oauthlib")
    previous_level = oauth_logger.level
    oauth_logger.setLevel(logging.WARNING)
    try:
        # The consent helper prints the URL to stdout. Stdout belongs to the MCP transport.
        with redirect_stdout(sys.stderr):
            credentials = flow.run_local_server(
                port=0,
                open_browser=browser_available,
                authorization_prompt_message="{url}",
            )
    except Exception as exc:
        raise CalendarError("Google Calendar authorization did not complete.") from exc
    finally:
        oauth_logger.setLevel(previous_level)

    _log("Google Calendar authorization completed")
    return credentials


def _can_open_browser() -> bool:
    try:
        webbrowser.get()
    except webbrowser.Error:
        return False
    return True


def _write_token(path: Path, credentials: Credentials) -> None:
    temporary = path.with_name(f".{path.name}.tmp.json")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary.write_text(credentials.to_json())
        temporary.chmod(0o600)
        temporary.replace(path)
    except OSError as exc:
        raise CalendarError("Google Calendar authorization could not be saved.") from exc
    finally:
        if temporary.exists():
            temporary.unlink(missing_ok=True)
