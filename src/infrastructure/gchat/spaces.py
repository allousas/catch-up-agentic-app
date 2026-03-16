"""Google Chat space listing and resolution."""

import logging

from googleapiclient.discovery import build

from src.infrastructure.gchat.auth import get_credentials

logger = logging.getLogger(__name__)


def list_all_spaces() -> list[dict]:
    """Paginate through all spaces the user is a member of."""
    creds = get_credentials()
    service = build("chat", "v1", credentials=creds, cache_discovery=False)
    spaces = []
    page_token = None

    while True:
        resp = service.spaces().list(pageSize=1000, pageToken=page_token).execute()
        spaces.extend(resp.get("spaces", []))
        page_token = resp.get("nextPageToken")
        if not page_token:
            break

    return spaces


def resolve_space(display_name: str) -> str:
    """Resolve a space display name to its full resource name (spaces/{id}).

    Args:
        display_name: The display name of the target space.

    Returns:
        The full resource name (e.g. "spaces/AAAA1234xyz").

    Raises:
        ValueError: If no space with the given display name is found.
    """
    for space in list_all_spaces():
        if space.get("displayName", "") == display_name:
            return space["name"]

    raise ValueError(
        f"Could not find a space with display name '{display_name}'. "
        "Ensure the user is a member of this space."
    )


def space_display_name(space: dict) -> str:
    """Derive a human-readable name for a space."""
    return space.get("displayName") or space.get("name", "").split("/")[-1]


def space_type_label(space: dict) -> str:
    """Return a readable label for the space type."""
    return space.get("spaceType", space.get("type", "UNKNOWN"))
