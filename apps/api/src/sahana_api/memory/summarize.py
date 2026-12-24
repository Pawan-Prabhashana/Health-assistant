"""Rolling short-term-memory summarization.

The summary covers the oldest messages of a thread and recall adds the newest, so
context stays bounded. Each refresh reads only the messages that left the recall
window since the last one, so its cost does not grow with the thread.
"""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from sahana_api.llm.base import ChatModel, Message
from sahana_api.memory.types import model_safe_content
from sahana_api.repositories.messages import MessageRepository
from sahana_api.repositories.sessions import SessionRepository

SUMMARY_SYSTEM = (
    "You maintain a running summary of a conversation with a hospital assistant. Merge the "
    "existing summary with the new messages. Keep the key facts and what the user wants, in "
    "under 120 words. Leave out names, phone numbers, record numbers, and other identifiers."
)


async def summarize_session(
    session: AsyncSession,
    model: ChatModel,
    session_id: uuid.UUID,
    *,
    keep_recent: int,
) -> str | None:
    """Fold messages older than the recall window into the summary.

    Returns the new summary, or ``None`` when nothing new needs summarizing.
    """
    threads = SessionRepository(session)
    messages = MessageRepository(session)
    thread = await threads.get_for_memory(session_id)
    if thread is None:
        return None
    already = thread.summarized_messages
    previous = thread.summary
    boundary = await messages.count_for_session(session_id) - keep_recent
    if boundary <= already:
        return None

    batch = await messages.list_for_session(session_id, offset=already, limit=boundary - already)
    transcript = "\n".join(f"{item.role.value}: {model_safe_content(item)}" for item in batch)
    # Give the connection back while the model works.
    await session.commit()

    completion = await model.complete(
        [
            Message("system", SUMMARY_SYSTEM),
            Message(
                "user",
                f"Existing summary:\n{previous or '(none)'}\n\nNew messages:\n{transcript}",
            ),
        ]
    )
    summary = completion.text.strip()
    if not summary:
        return None
    await threads.set_summary(session_id, summary, summarized_messages=boundary)
    return summary


async def maybe_refresh_summary(
    session: AsyncSession,
    model: ChatModel,
    session_id: uuid.UUID,
    *,
    threshold: int,
    keep_recent: int,
) -> str | None:
    """Refresh the summary once a thread is longer than ``threshold`` messages."""
    if await MessageRepository(session).count_for_session(session_id) <= threshold:
        return None
    return await summarize_session(session, model, session_id, keep_recent=keep_recent)
