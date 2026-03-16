"""Google Chat read state operations — get and update for spaces and threads."""

import logging

from googleapiclient.discovery import build

from src.infrastructure.gchat.auth import get_credentials

logger = logging.getLogger(__name__)


def get_space_read_state(space_id: str) -> str | None:
    """Get the lastReadTime for the authenticated user in a space.

    Returns None if the read state can't be fetched (e.g. the space has no messages).
    """
    creds = get_credentials()
    service = build("chat", "v1", credentials=creds, cache_discovery=False)
    try:
        name = f"users/me/spaces/{space_id}/spaceReadState"
        resp = service.users().spaces().getSpaceReadState(name=name).execute()
        return resp.get("lastReadTime")
    except Exception:
        logger.debug("Could not get read state for space %s", space_id, exc_info=True)
        return None


def get_thread_read_state(space_id: str, thread_id: str) -> str | None:
    """Get the lastReadTime for the authenticated user in a thread.

    Returns None if the read state can't be fetched.
    """
    creds = get_credentials()
    service = build("chat", "v1", credentials=creds, cache_discovery=False)
    try:
        name = f"users/me/spaces/{space_id}/threads/{thread_id}/threadReadState"
        resp = service.users().spaces().threads().getThreadReadState(name=name).execute()
        return resp.get("lastReadTime")
    except Exception:
        logger.debug("Could not get read state for thread %s in space %s", thread_id, space_id, exc_info=True)
        return None


def update_space_read_state(space_id: str, last_read_time: str) -> None:
    """Update the space read state to the given timestamp."""
    creds = get_credentials()
    service = build("chat", "v1", credentials=creds, cache_discovery=False)
    read_state_name = f"users/me/spaces/{space_id}/spaceReadState"
    service.users().spaces().updateSpaceReadState(
        name=read_state_name,
        body={"lastReadTime": last_read_time},
        updateMask="lastReadTime",
    ).execute()
