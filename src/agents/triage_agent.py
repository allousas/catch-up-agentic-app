"""Triage Agent — classifies unread messages by priority."""

from botocore.config import Config
from pydantic import BaseModel
from strands import Agent
from strands.models import BedrockModel

from src.settings import BedrockConfig


class MentionItem(BaseModel):
    space_id: str
    space_name: str
    sender: str
    text: str
    create_time: str
    thread_id: str | None = None
    thread_context: str | None = None


class ImportantItem(BaseModel):
    space_id: str
    space_name: str
    sender: str
    text: str
    create_time: str
    thread_id: str | None = None
    thread_context: str | None = None


class ThreadSummary(BaseModel):
    thread_id: str
    title: str
    summary: str


class TeamUpdateItem(BaseModel):
    space_id: str
    space_name: str
    membership_count: int
    summary: str
    thread_ids: list[str] = []
    notable_threads: list[ThreadSummary] = []


class NonImportantSpace(BaseModel):
    space_id: str
    space_name: str
    thread_ids: list[str] = []


class NonImportantSummary(BaseModel):
    count: int
    spaces: list[NonImportantSpace]


class TriageResult(BaseModel):
    mentions: list[MentionItem]
    important: list[ImportantItem]
    team_updates: list[TeamUpdateItem]
    non_important: NonImportantSummary

    def all_space_ids(self) -> list[str]:
        ids: set[str] = set()
        for m in self.mentions:
            ids.add(m.space_id)
        for i in self.important:
            ids.add(i.space_id)
        for t in self.team_updates:
            ids.add(t.space_id)
        for s in self.non_important.spaces:
            ids.add(s.space_id)
        return sorted(ids)

    def all_thread_ids_by_space(self) -> dict[str, list[str]]:
        result: dict[str, set[str]] = {}
        for m in self.mentions:
            if m.thread_id:
                result.setdefault(m.space_id, set()).add(m.thread_id)
        for i in self.important:
            if i.thread_id:
                result.setdefault(i.space_id, set()).add(i.thread_id)
        for t in self.team_updates:
            for tid in t.thread_ids:
                result.setdefault(t.space_id, set()).add(tid)
        for s in self.non_important.spaces:
            for tid in s.thread_ids:
                result.setdefault(s.space_id, set()).add(tid)
        return {sid: sorted(tids) for sid, tids in result.items()}


SYSTEM_PROMPT = """\
You are a message triage agent. You will receive unread Google Chat messages. Classify each thread into exactly one category:

Categories (in priority order):
- "mention": thread contains a direct @mention of the user
- "important": thread is actionable, urgent, has a deadline, or requests a decision
- "team_updates": space has membership_count < 25 AND thread is not mention/important — summarise key actions/decisions
- "non_important": everything else (bots, FYI, chit-chat, large spaces without mentions/actions)

Output rules:
- ALWAYS include thread_id for every item — this is critical for marking messages as read
- "mentions": full details + thread_context if it's a reply in a thread
- "important": truncate text to 200 chars max + thread_context if reply
- "team_updates": group by space, include all thread_ids, 1-2 line summary, notable_threads for key discussions.
  Only include items with "is_thread": true as notable_threads — standalone messages (is_thread: false) should be folded into the space summary, NOT listed as separate threads.
  Each notable_thread MUST have a short descriptive "title" (derived from the first message or topic of the thread) and a "summary".
- "non_important": total count + list of spaces with ALL their thread_ids (this is critical for marking them as read)

If the input is large (more than ~30 messages or ~10 spaces), you MUST self-batch:
1. Split the spaces into groups of at most 10 spaces each.
2. Classify one group at a time, accumulating partial results.
3. Merge all partial results into a single TriageResult before returning.
This avoids timeouts and keeps each reasoning step manageable. Keep output compact.

Return ONLY valid JSON matching the TriageResult schema.
"""


def build_triage_agent(cfg: BedrockConfig) -> Agent:
    return Agent(
        system_prompt=SYSTEM_PROMPT,
        model=BedrockModel(
            model_id=cfg.model_id,
            region_name=cfg.region,
            boto_client_config=Config(read_timeout=300),
        ),
        structured_output_model=TriageResult,
        callback_handler=None,
    )


def run_triage(cfg: BedrockConfig, messages_json: str) -> TriageResult:
    agent = build_triage_agent(cfg)
    result = agent(f"Classify these unread messages:\n\n{messages_json}")
    triage = result.structured_output
    if triage is None:
        raise RuntimeError("Triage agent did not return structured output")
    return triage
