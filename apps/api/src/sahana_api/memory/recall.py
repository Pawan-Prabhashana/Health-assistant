"""Short-term memory recall for the graph's ``memory_recall`` node."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager

from sqlalchemy.ext.asyncio import AsyncSession

from sahana_api.llm.base import MessageRole
from sahana_api.memory.types import MemoryContext, MemoryTurn, model_safe_content
from sahana_api.repositories.messages import MessageRepository
from sahana_api.repositories.sessions import SessionRepository

SessionProvider = Callable[[], AbstractAsyncContextManager[AsyncSession]]

_ROLE_MAP: dict[str, MessageRole] = {"user": "user", "assistant": "assistant", "system": "system"}


async def recall(
    session_provider: SessionProvider, session_id: uuid.UUID, *, recall_turns: int
) -> MemoryContext:
    """Load the rolling summary and the last ``recall_turns`` messages of a thread."""
    async with session_provider() as session:
        thread = await SessionRepository(session).get_for_memory(session_id)
        summary = thread.summary if thread is not None else None
        messages = await MessageRepository(session).recent(session_id, recall_turns)
    turns = [
        MemoryTurn(role=_ROLE_MAP[message.role.value], content=model_safe_content(message))
        for message in messages
    ]
    return MemoryContext(summary=summary, turns=turns)
