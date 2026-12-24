"""Short-term memory types: a rolling summary plus the last few messages."""

from __future__ import annotations

from dataclasses import dataclass, field

from sahana_api.llm.base import Message, MessageRole
from sahana_api.models.message import Message as StoredMessage

# Stands in for a patient-record reply whenever a thread is sent to a model.
RECORD_PLACEHOLDER = "[The caller's own appointment record was shown here.]"


@dataclass(frozen=True)
class MemoryTurn:
    """One recalled message."""

    role: MessageRole
    content: str


@dataclass(frozen=True)
class MemoryContext:
    """A bounded conversational context."""

    summary: str | None = None
    turns: list[MemoryTurn] = field(default_factory=list)

    def is_empty(self) -> bool:
        return self.summary is None and not self.turns


def model_safe_content(message: StoredMessage) -> str:
    """Return a message as a model may see it, without patient-record replies."""
    if message.meta.get("route") == "crm":
        return RECORD_PLACEHOLDER
    return message.content


def memory_to_messages(memory: MemoryContext | None) -> list[Message]:
    """Convert recalled memory into the messages that precede the current one."""
    if memory is None or memory.is_empty():
        return []
    messages: list[Message] = []
    if memory.summary:
        messages.append(Message("system", f"Summary of the conversation so far: {memory.summary}"))
    messages.extend(Message(turn.role, turn.content) for turn in memory.turns)
    return messages
