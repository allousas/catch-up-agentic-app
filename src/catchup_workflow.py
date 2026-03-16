"""Catch-up Workflow — sequential multi-agent workflow for Google Chat.

Pipeline:
  1. Fetch            — fetches unread messages (function call, no LLM)
  2. Triage Agent     — classifies messages (reasoning)
  3. Summariser Agent — produces catch-up summary (reasoning)
  4. Inform           — sends the summary via Google Chat (function call, no LLM)
  5. Clean up         — marks unread spaces/threads as read (function call, no LLM)

Only steps 2 and 3 need LLM reasoning. Steps 1, 4 and 5 are pure function calls.
"""

import logging

from src.agents.summariser_agent import build_summariser_agent
from src.agents.triage_agent import run_triage
from src.infrastructure.gchat.mark_read import mark_messages_as_read
from src.infrastructure.gchat.messages import send_message
from src.infrastructure.gchat.read_state import get_space_read_state, update_space_read_state
from src.infrastructure.gchat.spaces import resolve_space
from src.infrastructure.gchat.unread import get_unread_messages
from src.settings import Settings

logger = logging.getLogger(__name__)


def catchup_workflow(cfg: Settings) -> str:
    """Run the full catch-up workflow sequentially."""

    logger.info("🚀 Starting Google Chat catch-up workflow")
    logger.info("   Delivery: %s", cfg.google_chat_summary_channel)

    # Step 1: Fetch unread messages (no LLM needed)
    logger.info("Step 1/5: Fetching unread messages...")
    unread = get_unread_messages()
    logger.info("   Found %d unread messages across %d spaces",
                unread.total_unread, unread.spaces_with_unread)

    # Collect space IDs from the raw unread data (source of truth for cleanup)
    all_space_ids: set[str] = {space_msgs.space_id for space_msgs in unread.spaces}

    # Step 2: Triage — classify messages
    logger.info("Step 2/5: Triaging ...")
    triage = run_triage(cfg.bedrock_model, str(unread))
    important_count = len(triage.mentions) + len(triage.important)
    logger.info("   Triaged %d messages: %d require attention",
                unread.total_unread, important_count)

    triage_json = triage.model_dump_json(indent=2)

    # Step 3: Summarise — produce a human-readable summary
    logger.info("Step 3/5: Composing summary...")
    summariser_agent = build_summariser_agent(cfg.bedrock_model)
    summary_result = summariser_agent(
        f"Summarise these triaged messages:\n\n{triage_json}"
    )
    summary_output = str(summary_result)
    logger.info("   Generated summary: %d spaces, %d important messages",
                unread.spaces_with_unread, important_count)

    # Resolve the summary space once — used for both sending and excluding from cleanup
    summary_space_resource = resolve_space(cfg.google_chat_summary_channel)
    summary_space_id = summary_space_resource.split("/")[-1]

    # Step 4: Inform — send the summary directly (no LLM needed)
    # Save read state before sending so we can restore it — sending as yourself
    # auto-marks the space as read in Google Chat.
    logger.info("Step 4/5: Dispatching summary...")
    previous_read_time = get_space_read_state(summary_space_id)
    send_result = send_message(summary_space_resource, summary_output)
    if previous_read_time:
        update_space_read_state(summary_space_id, previous_read_time)
    logger.info("   Summary delivered via %s: %s", cfg.google_chat_summary_channel, send_result)

    # Step 5: Clean up — mark spaces/threads as read directly (no LLM needed)
    # Use IDs collected from raw unread data (not triage) so nothing is missed.
    # Exclude the summary channel so the new summary itself appears unread.
    all_space_ids.discard(summary_space_id)

    space_ids_list = sorted(all_space_ids)

    logger.info("Step 5/5: Marking spaces as read...")
    cleanup_result = mark_messages_as_read(space_ids=space_ids_list)
    logger.info("   %s", cleanup_result)

    non_important_count = triage.non_important.count
    marked_read_count = len(space_ids_list)
    logger.info("")
    logger.info("✅ Workflow complete!")
    logger.info("   Total messages: %d", unread.total_unread)
    logger.info("   Important/mentioned: %d", important_count)
    logger.info("   Team updates: %d", len(triage.team_updates))
    logger.info("   Non-important: %d", non_important_count)
    logger.info("   Spaces marked as read: %d", marked_read_count)
    logger.info("   Summary delivered via: %s", cfg.google_chat_summary_channel)

    return summary_output
