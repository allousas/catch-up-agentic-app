"""Google Chat message sending and listing."""

import logging

from googleapiclient.discovery import build

from src.infrastructure.gchat.auth import get_credentials

logger = logging.getLogger(__name__)


def send_message(space_resource: str, message: str) -> str:
    """Send a message to a Google Chat space.

    Args:
        space_resource: Full space resource name (e.g. "spaces/AAAA1234xyz").
        message: The message text to send.

    Returns:
        Confirmation string with the sent message name.
    """
    creds = get_credentials()
    service = build("chat", "v1", credentials=creds, cache_discovery=False)

    resp = (
        service.spaces()
        .messages()
        .create(
            parent=space_resource,
            body={"text": message},
        )
        .execute()
    )

    msg_name = resp.get("name", "unknown")
    logger.info("Sent message to %s: %s", space_resource, msg_name)
    return f"Message sent successfully: {msg_name}"


def list_messages_after(space_id: str, after_time: str) -> list[dict]:
    """Paginate through all messages in a space created after the given timestamp."""
    creds = get_credentials()
    service = build("chat", "v1", credentials=creds, cache_discovery=False)
    messages = []
    page_token = None
    filter_str = f'createTime > "{after_time}"'

    while True:
        resp = (
            service.spaces()
            .messages()
            .list(
                parent=f"spaces/{space_id}",
                pageSize=1000,
                pageToken=page_token,
                filter=filter_str,
                orderBy="createTime ASC",
            )
            .execute()
        )
        messages.extend(resp.get("messages", []))
        page_token = resp.get("nextPageToken")
        if not page_token:
            break

    return messages
