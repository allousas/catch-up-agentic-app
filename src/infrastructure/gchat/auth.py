"""Shared Google Chat OAuth2 credentials."""

from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials

from src.settings import settings


def get_credentials() -> Credentials:
    """Load OAuth2 credentials from a shared token.json (same format as gsuite-mcp).

    The token file must contain: type, client_id, client_secret, refresh_token.
    Configure gchat_token_path in settings.yml or override via GCHAT_TOKEN_PATH env var.
    """
    token_path = Path(settings.gchat_token_path)
    if not token_path.exists():
        raise FileNotFoundError(
            f"Token file not found at '{settings.gchat_token_path}'. "
            "Set gchat_token_path in settings.yml or GCHAT_TOKEN_PATH env var."
        )

    creds = Credentials.from_authorized_user_file(str(token_path))

    if creds.expired and creds.refresh_token:
        creds.refresh(Request())

    return creds
