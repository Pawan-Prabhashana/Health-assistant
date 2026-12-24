"""Rolling summaries and the chat rate limit, against Postgres."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from sahana_api.auth.principal import Principal
from sahana_api.llm.fake import FakeChatModel
from sahana_api.memory.recall import recall
from sahana_api.memory.summarize import maybe_refresh_summary
from sahana_api.models.enums import MessageRole
from sahana_api.repositories.messages import MessageRepository
from sahana_api.repositories.sessions import SessionRepository
from tests.conftest import ChatClientFactory
from tests.support import fake_models, new_thread

pytestmark = pytest.mark.pg


async def test_auto_summary_refreshes_past_threshold_and_closes_gap(
    db_session: AsyncSession, session_provider: Callable[[], Any]
) -> None:
    thread = await SessionRepository(db_session).create(Principal(guest_id=uuid.uuid4()))
    await db_session.flush()
    repo = MessageRepository(db_session)
    # Six messages (three turns); the first carries a fact that will fall outside
    # the last-2 recall window as the thread grows.
    contents = [
        "my name is Alex",
        "hello Alex",
        "what are visiting hours",
        "ten to eight",
        "is there parking",
        "yes, on level 2",
    ]
    for index, content in enumerate(contents):
        role = MessageRole.USER if index % 2 == 0 else MessageRole.ASSISTANT
        await repo.add(thread.id, role, content)
    await db_session.flush()

    summary_model = FakeChatModel(role="guardrail", text="Running summary: caller is Alex.")

    # Below the threshold nothing is summarized.
    assert (
        await maybe_refresh_summary(
            db_session, summary_model, thread.id, threshold=100, keep_recent=2
        )
        is None
    )

    # Past the threshold the rolling summary is refreshed without a manual call.
    refreshed = await maybe_refresh_summary(
        db_session, summary_model, thread.id, threshold=4, keep_recent=2
    )
    assert refreshed == "Running summary: caller is Alex."
    await db_session.flush()

    # Recall now returns the summary plus only the last two turns; the dropped
    # middle turn ("my name is Alex") survives via the summary, not the window.
    memory = await recall(session_provider, thread.id, recall_turns=2)
    assert memory.summary == "Running summary: caller is Alex."
    assert len(memory.turns) == 2
    assert all("my name is Alex" not in turn.content for turn in memory.turns)


async def test_summary_reads_only_what_is_new(db_session: AsyncSession) -> None:
    thread = await SessionRepository(db_session).create(Principal(guest_id=uuid.uuid4()))
    repo = MessageRepository(db_session)
    model = FakeChatModel(role="guardrail", text="Summary.")
    for index in range(4):
        await repo.add(thread.id, MessageRole.USER, f"old {index}")
    await maybe_refresh_summary(db_session, model, thread.id, threshold=2, keep_recent=2)
    for index in range(2):
        await repo.add(thread.id, MessageRole.USER, f"new {index}")
    await maybe_refresh_summary(db_session, model, thread.id, threshold=2, keep_recent=2)

    second = model.complete_calls[1][-1].content
    assert "Existing summary:\nSummary." in second
    assert "old 2" in second
    assert "old 3" in second
    assert "old 0" not in second
    assert "new 0" not in second


async def test_chat_rate_limit_returns_429_with_retry_after(
    build_chat_client: ChatClientFactory,
) -> None:
    async with build_chat_client(fake_models(), rate_limit="1/minute") as client:
        body = {"session_id": await new_thread(client), "message": "Hello."}
        assert (await client.post("/chat", json=body)).status_code == 200
        second = await client.post("/chat", json=body)
    assert second.status_code == 429
    assert second.json()["error"]["code"] == "rate_limited"
    assert int(second.headers["Retry-After"]) >= 1
