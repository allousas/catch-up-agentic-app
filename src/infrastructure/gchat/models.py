"""Data models for Google Chat messages."""

import json
from dataclasses import dataclass, field


@dataclass
class Sender:
    name: str
    display_name: str
    type: str


@dataclass
class Message:
    id: str
    space_id: str
    space_name: str
    sender: Sender
    text: str
    create_time: str
    thread_id: str | None = None
    is_thread_reply: bool = False


@dataclass
class Thread:
    thread_id: str
    space_id: str
    space_name: str
    messages: list[Message] = field(default_factory=list)

    @property
    def message_count(self) -> int:
        return len(self.messages)

    @property
    def is_multi_message(self) -> bool:
        return len(self.messages) > 1

    @property
    def is_thread(self) -> bool:
        """True if this is a real threaded conversation (has replies), not a standalone message."""
        return len(self.messages) > 1 or any(m.is_thread_reply for m in self.messages)

    @property
    def participants(self) -> list[str]:
        seen: set[str] = set()
        result: list[str] = []
        for m in self.messages:
            name = m.sender.display_name or m.sender.name
            if name not in seen:
                seen.add(name)
                result.append(name)
        return result


@dataclass
class SpaceMessages:
    space_id: str
    space_display_name: str
    space_type: str
    membership_count: int
    unread_count: int
    messages: list[Message] = field(default_factory=list)
    threads: list[Thread] = field(default_factory=list)


@dataclass
class UnreadMessagesResult:
    total_unread: int
    spaces_with_unread: int
    spaces: list[SpaceMessages] = field(default_factory=list)

    def __str__(self) -> str:
        return json.dumps(to_dict(self), indent=2)


def to_dict(obj) -> dict | list | str:
    """Recursively convert dataclass instances to dicts for JSON serialization."""
    if hasattr(obj, "__dataclass_fields__"):
        d = {k: to_dict(v) for k, v in obj.__dict__.items()}
        if isinstance(obj, Thread):
            d["is_thread"] = obj.is_thread
        return d
    if isinstance(obj, list):
        return [to_dict(i) for i in obj]
    return obj
