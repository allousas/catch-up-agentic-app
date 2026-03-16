# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

```bash
# Install dependencies
poetry install

# Run the workflow
poetry run python main.py

# Run tests
poetry run pytest
poetry run pytest tests/test_foo.py::test_bar  # single test
```

## Architecture

A sequential 5-step Google Chat catch-up pipeline orchestrated in `src/catchup_workflow.py`. Only steps 2 and 3 invoke LLMs (via Amazon Bedrock through the strands-agents framework). The rest are direct Google Chat API calls.

```
1. Fetch       → get_unread_messages()          — 3-phase concurrent scan (space-level, fetch, thread-level)
2. Triage      → run_triage()                   — LLM classifies into mentions/important/team_updates/non_important
3. Summarise   → build_summariser_agent()        — LLM produces human-readable summary with Chat links
4. Inform      → send_message()                  — posts summary to a configured Chat space
5. Clean up    → mark_messages_as_read()         — marks processed spaces/threads as read
```

### Key design decisions

- **Data models split**: `src/infrastructure/gchat/models.py` uses plain dataclasses (Message, Thread, SpaceMessages, UnreadMessagesResult) for the raw Chat data. `src/agents/triage_agent.py` defines separate Pydantic models (TriageResult, MentionItem, etc.) for the LLM structured output.
- **Triage agent uses structured output**: Returns a `TriageResult` Pydantic model via `structured_output_model`, not free-form text.
- **Summariser agent returns free-form text**: The summary is `str(agent_result)`, not structured output.
- **Auth is shared**: `src/infrastructure/gchat/auth.py` loads OAuth2 credentials from a token file. All gchat modules call `get_credentials()` and build their own service clients.
- **Read state preservation**: Before posting to the summary channel, the workflow saves and restores its read state so the new summary appears unread.

## Configuration

Settings are loaded in `src/settings.py` via pydantic-settings: YAML defaults from `config/settings.yml` with automatic env var overrides. Nested fields use `__` delimiter (e.g. `BEDROCK_MODEL__MODEL_ID`).

Key settings: `bedrock_model` (model_id + region), `google_chat_summary_channel`, `gchat_token_path`.

## Environment variables

- `GCHAT_TOKEN_PATH` — path to OAuth2 token.json (default: `token.json`)
- `GCHAT_MAX_WORKERS` — concurrency for Chat API calls (default: 50)
- `GCHAT_THREAD_LOOKBACK_HOURS` — how far back to check thread read states (default: 48)
- AWS credentials must be configured for Bedrock access
