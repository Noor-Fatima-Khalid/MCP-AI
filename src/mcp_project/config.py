"""Environment-backed settings. Secrets stay in the credentials files."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

CALENDAR_SCOPE = "https://www.googleapis.com/auth/calendar"

_DEFAULT_CREDENTIALS_PATH = "credentials/credentials.json"
_DEFAULT_TOKEN_PATH = "credentials/token.json"
_DEFAULT_CALENDAR_ID = "primary"


@dataclass(frozen=True)
class Settings:
    """Paths and the default calendar id. Tokens are never stored here."""

    credentials_path: Path
    token_path: Path
    calendar_id: str
    scopes: tuple[str, ...]


def load_settings() -> Settings:
    """Load settings from the environment, applying defaults for empty values."""
    load_dotenv()
    return Settings(
        credentials_path=Path(_setting("GOOGLE_CREDENTIALS_PATH", _DEFAULT_CREDENTIALS_PATH)),
        token_path=Path(_setting("GOOGLE_TOKEN_PATH", _DEFAULT_TOKEN_PATH)),
        calendar_id=_setting("GOOGLE_CALENDAR_ID", _DEFAULT_CALENDAR_ID),
        scopes=(CALENDAR_SCOPE,),
    )


def _setting(name: str, default: str) -> str:
    value = os.environ.get(name)
    if value is None or not value.strip():
        return default
    return value.strip()
