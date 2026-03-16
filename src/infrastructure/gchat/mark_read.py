"""Google Chat mark-as-read operations for spaces."""

import logging
import os
from concurrent.futures import ThreadPoolExecutor, as_completed

from googleapiclient.discovery import build

from src.infrastructure.gchat.auth import get_credentials

logger = logging.getLogger(__name__)

MAX_WORKERS = int(os.environ.get("GCHAT_MAX_WORKERS", "50"))


def _mark_space_as_read(space_id: str) -> tuple[str, str | None]:
    """Mark a single space as read. Returns (space_id, error_or_None)."""
    creds = get_credentials()
    service = build("chat", "v1", credentials=creds, cache_discovery=False)

    try:
        resp = (
            service.spaces()
            .messages()
            .list(
                parent=f"spaces/{space_id}",
                pageSize=1,
                orderBy="createTime desc",
            )
            .execute()
        )
        messages = resp.get("messages", [])
        if not messages:
            return space_id, None

        latest_time = messages[0].get("createTime", "")

        read_state_name = f"users/me/spaces/{space_id}/spaceReadState"
        read_state = service.users().spaces().getSpaceReadState(name=read_state_name).execute()
        last_read = read_state.get("lastReadTime", "")

        if last_read and last_read >= latest_time:
            return space_id, None

        service.users().spaces().updateSpaceReadState(
            name=read_state_name,
            body={"lastReadTime": latest_time},
            updateMask="lastReadTime",
        ).execute()

        logger.info("Marked space %s as read (up to %s)", space_id, latest_time)
        return space_id, None

    except Exception as e:
        logger.warning("Failed to mark space %s as read: %s", space_id, e)
        return space_id, str(e)


def mark_messages_as_read(space_ids: list[str]) -> str:
    """Mark spaces as read in Google Chat.

    Note: The Google Chat API does not support marking individual threads as read,
    so only space-level read state is updated.

    Args:
        space_ids: List of space IDs to mark as read.

    Returns:
        Summary of how many spaces were marked as read and any failures.
    """
    if not space_ids:
        return "No space IDs provided — nothing to mark as read."

    logger.info("Marking %d space(s) as read...", len(space_ids))
    space_succeeded = []
    space_failed = []

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        futures = {
            executor.submit(_mark_space_as_read, sid): sid
            for sid in space_ids
        }
        for future in as_completed(futures):
            space_id, error = future.result()
            if error:
                space_failed.append(f"{space_id}: {error}")
            else:
                space_succeeded.append(space_id)

    result = f"Marked {len(space_succeeded)} space(s) as read."
    if space_failed:
        result += f" Failed for {len(space_failed)} space(s): {'; '.join(space_failed)}"

    return result
