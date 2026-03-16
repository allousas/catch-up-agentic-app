"""Fetch all unread Google Chat messages across spaces.

Uses a three-phase approach:
1. Fast concurrent scan to find spaces with unread messages at the space level.
2. Fetch full messages for those spaces.
3. Scan remaining spaces for unread threads (within a configurable lookback window).
"""

import logging
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone

from googleapiclient.discovery import build

from src.infrastructure.gchat.auth import get_credentials
from src.infrastructure.gchat.messages import list_messages_after
from src.infrastructure.gchat.models import Message, Sender, SpaceMessages, Thread, UnreadMessagesResult
from src.infrastructure.gchat.read_state import get_space_read_state, get_thread_read_state
from src.infrastructure.gchat.spaces import list_all_spaces, space_display_name, space_type_label
from src.infrastructure.gchat.users import resolve_user_names

logger = logging.getLogger(__name__)

MAX_WORKERS = int(os.environ.get("GCHAT_MAX_WORKERS", "50"))
THREAD_LOOKBACK_HOURS = int(os.environ.get("GCHAT_THREAD_LOOKBACK_HOURS", "48"))


def _parse_message(msg: dict, space_id: str, display_name: str) -> Message:
    """Convert a raw API message dict into a Message dataclass."""
    sender_data = msg.get("sender", {})
    thread_data = msg.get("thread", {})

    msg_name = msg.get("name", "")
    msg_id = msg_name.split("/")[-1] if msg_name else ""

    thread_name = thread_data.get("name")
    thread_id = thread_name.split("/")[-1] if thread_name else None

    return Message(
        id=msg_id,
        space_id=space_id,
        space_name=display_name,
        sender=Sender(
            name=sender_data.get("name", ""),
            display_name=sender_data.get("displayName", ""),
            type=sender_data.get("type", "HUMAN"),
        ),
        text=msg.get("text", ""),
        create_time=msg.get("createTime", ""),
        thread_id=thread_id,
        is_thread_reply=msg.get("threadReply", False),
    )


def _resolve_unknown_senders(parsed: list[Message]) -> None:
    """Resolve display names for senders that the Chat API didn't provide."""
    unknown = {msg.sender.name for msg in parsed if msg.sender.name and not msg.sender.display_name}
    if not unknown:
        return
    names_map = resolve_user_names(unknown)
    for msg in parsed:
        if not msg.sender.display_name and msg.sender.name in names_map:
            msg.sender.display_name = names_map[msg.sender.name]


def _group_into_threads(parsed: list[Message], space_id: str, display_name: str) -> list[Thread]:
    """Group parsed messages into Thread objects."""
    thread_map: dict[str, list[Message]] = {}
    for msg in parsed:
        key = msg.thread_id or msg.id
        thread_map.setdefault(key, []).append(msg)

    return [
        Thread(
            thread_id=tid,
            space_id=space_id,
            space_name=display_name,
            messages=sorted(msgs, key=lambda m: m.create_time),
        )
        for tid, msgs in thread_map.items()
    ]


def _build_space_messages(space: dict, raw_messages: list[dict]) -> SpaceMessages | None:
    """Parse raw API messages into a SpaceMessages for a given space."""
    if not raw_messages:
        return None

    sid = space.get("name", "").split("/")[-1]
    display = space_display_name(space)
    stype = space_type_label(space)

    parsed = [_parse_message(m, sid, display) for m in raw_messages]
    _resolve_unknown_senders(parsed)
    threads = _group_into_threads(parsed, sid, display)

    return SpaceMessages(
        space_id=sid,
        space_display_name=display,
        space_type=stype,
        membership_count=space.get("membershipCount", 0),
        unread_count=len(parsed),
        messages=parsed,
        threads=threads,
    )


# -- Phase helpers (run concurrently per space) --------------------------------


def _has_unread(space: dict) -> tuple[dict, str | None]:
    """Phase 1: Quick check if a space has unread messages at the space level."""
    creds = get_credentials()
    service = build("chat", "v1", credentials=creds, cache_discovery=False)
    space_id = space.get("name", "").split("/")[-1]

    last_read_time = get_space_read_state(space_id)

    try:
        resp = (
            service.spaces()
            .messages()
            .list(parent=f"spaces/{space_id}", pageSize=1, orderBy="createTime desc")
            .execute()
        )
        messages = resp.get("messages", [])
    except Exception:
        logger.debug("Could not list messages for space %s", space_id, exc_info=True)
        return space, None

    if not messages:
        return space, None

    latest_create_time = messages[0].get("createTime", "")

    if last_read_time is None:
        return space, "1970-01-01T00:00:00Z"

    if latest_create_time > last_read_time:
        return space, last_read_time

    return space, None


def _fetch_unread(space: dict, last_read_time: str) -> SpaceMessages | None:
    """Phase 2: Fetch all unread messages for a space confirmed to have unreads."""
    space_id = space.get("name", "").split("/")[-1]
    raw_messages = list_messages_after(space_id, last_read_time)
    return _build_space_messages(space, raw_messages)


def _find_unread_threads(space: dict, lookback_hours: int) -> SpaceMessages | None:
    """Phase 3: Check if a space has unread threads within the lookback window.

    This catches spaces that appear unread in the UI due to thread replies,
    even when the space-level read state is current.
    """
    creds = get_credentials()
    service = build("chat", "v1", credentials=creds, cache_discovery=False)
    space_id = space.get("name", "").split("/")[-1]

    cutoff = (datetime.now(timezone.utc) - timedelta(hours=lookback_hours)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")

    try:
        resp = (
            service.spaces()
            .messages()
            .list(
                parent=f"spaces/{space_id}",
                pageSize=100,
                filter=f'createTime > "{cutoff}"',
                orderBy="createTime desc",
            )
            .execute()
        )
        recent_msgs = resp.get("messages", [])
    except Exception:
        logger.debug("Could not list recent messages for space %s", space_id, exc_info=True)
        return None

    if not recent_msgs:
        return None

    # Group messages by thread
    thread_msgs: dict[str, list[dict]] = {}
    for m in recent_msgs:
        t = m.get("thread", {}).get("name", "")
        if t:
            tid = t.split("/")[-1]
            thread_msgs.setdefault(tid, []).append(m)

    # Find threads with unread messages
    unread_raw_msgs: list[dict] = []
    for tid, msgs in thread_msgs.items():
        latest_thread_time = max(m.get("createTime", "") for m in msgs)
        thread_read_time = get_thread_read_state(space_id, tid)

        if thread_read_time is None or latest_thread_time > thread_read_time:
            unread_raw_msgs.extend(msgs)

    if not unread_raw_msgs:
        return None

    return _build_space_messages(space, unread_raw_msgs)


# -- Main function -------------------------------------------------------------


def get_unread_messages() -> UnreadMessagesResult:
    """Fetch all unread Google Chat messages across spaces (excludes private DMs).

    Uses a three-phase approach:
    1. Fast concurrent scan to find spaces with unread messages at the space level.
    2. Fetch all messages (including thread replies) for those unread spaces.
    3. For spaces that passed phase 1 as "read", check for unread threads within
       a configurable lookback window (GCHAT_THREAD_LOOKBACK_HOURS, default 48h).

    Returns:
        UnreadMessagesResult with total_unread, spaces_with_unread, and spaces (each with
        messages grouped into threads).
    """
    all_spaces = list_all_spaces()
    DM_TYPES = {"DIRECT_MESSAGE", "DM"}
    spaces = [s for s in all_spaces if s.get("spaceType", s.get("type", "")) not in DM_TYPES]
    logger.info("Found %d spaces (%d after skipping DMs), scanning for unread with %d workers",
                len(all_spaces), len(spaces), MAX_WORKERS)

    # Phase 1: Fast concurrent scan
    spaces_with_unread: list[tuple[dict, str]] = []
    spaces_read_at_space_level: list[dict] = []

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        futures = {executor.submit(_has_unread, space): space for space in spaces}
        for future in as_completed(futures):
            try:
                space, last_read_time = future.result()
                if last_read_time is not None:
                    spaces_with_unread.append((space, last_read_time))
                else:
                    spaces_read_at_space_level.append(space)
            except Exception:
                logger.debug("Failed to scan space", exc_info=True)

    logger.info("Phase 1 done: %d/%d spaces have unread messages at space level",
                len(spaces_with_unread), len(spaces))

    # Phase 2: Fetch full messages for spaces with space-level unreads
    result_spaces: list[SpaceMessages] = []

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        futures = {
            executor.submit(_fetch_unread, space, lrt): space
            for space, lrt in spaces_with_unread
        }
        for future in as_completed(futures):
            try:
                space_msgs = future.result()
                if space_msgs is not None:
                    result_spaces.append(space_msgs)
            except Exception:
                logger.debug("Failed to fetch unread messages", exc_info=True)

    logger.info("Phase 2 done: fetched messages for %d spaces", len(result_spaces))

    # Phase 3: Check remaining spaces for unread threads
    thread_only_spaces: list[SpaceMessages] = []

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        futures = {
            executor.submit(_find_unread_threads, space, THREAD_LOOKBACK_HOURS): space
            for space in spaces_read_at_space_level
        }
        for future in as_completed(futures):
            try:
                space_msgs = future.result()
                if space_msgs is not None:
                    thread_only_spaces.append(space_msgs)
            except Exception:
                logger.debug("Failed to check thread read states", exc_info=True)

    if thread_only_spaces:
        logger.info("Phase 3 done: %d additional spaces have unread threads", len(thread_only_spaces))
        result_spaces.extend(thread_only_spaces)
    else:
        logger.info("Phase 3 done: no additional spaces with unread threads")

    total_unread = sum(s.unread_count for s in result_spaces)

    result = UnreadMessagesResult(
        total_unread=total_unread,
        spaces_with_unread=len(result_spaces),
        spaces=result_spaces,
    )

    logger.info("Found %d unread messages across %d spaces", total_unread, len(result_spaces))
    return result
