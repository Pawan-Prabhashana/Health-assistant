"""SSE streaming chat: event protocol, persistence, and disconnect safety."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncGenerator, AsyncIterator, Sequence
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from sahana_api.auth.principal import Principal
from sahana_api.chat.service import stream_chat
from sahana_api.config import Settings
from sahana_api.graph.context import RequestContext
from sahana_api.graph.pipeline import build_graph
from sahana_api.llm.base import LLMTimeoutError, Message, StreamEvent, TextDelta
from sahana_api.llm.fake import FakeChatModel
from sahana_api.repositories.messages import MessageRepository
from sahana_api.repositories.sessions import SessionRepository
from sahana_api.tools.tavily import FakeTavilyClient
from sahana_api.tools.wiring import build_real_deps
from tests.conftest import ChatClientFactory
from tests.support import OFF_TOPIC, fake_models, new_thread

pytestmark = pytest.mark.pg


def _event_names(raw: str) -> list[str]:
    names: list[str] = []
    for block in raw.split("\n\n"):
        for line in block.splitlines():
            if line.startswith("event: "):
                names.append(line.removeprefix("event: "))
    return names


async def _own_thread(db_session: AsyncSession) -> uuid.UUID:
    thread = await SessionRepository(db_session).create(Principal(guest_id=uuid.uuid4()))
    return thread.id


async def _collect(client: AsyncClient, session_id: str, message: str) -> str:
    raw = ""
    async with client.stream(
        "POST", "/chat/stream", json={"session_id": session_id, "message": message}
    ) as response:
        assert response.status_code == 200
        async for chunk in response.aiter_text():
            raw += chunk
    return raw


async def test_stream_tool_backed_is_routing_deltas_final(
    build_chat_client: ChatClientFactory, db_session: AsyncSession
) -> None:
    async with build_chat_client(fake_models()) as client:
        session_id = await new_thread(client)
        raw = await _collect(client, session_id, "Hey there.")

    names = _event_names(raw)
    assert names[0] == "routing"
    assert names[-1] == "final"
    assert "delta" in names


async def test_stream_refusal_is_routing_then_single_final(
    build_chat_client: ChatClientFactory, db_session: AsyncSession
) -> None:
    async with build_chat_client(fake_models(guardrail=OFF_TOPIC)) as client:
        session_id = await new_thread(client)
        raw = await _collect(client, session_id, "Weather in Paris?")

    names = _event_names(raw)
    assert names == ["routing", "final"]
    assert "delta" not in names


async def test_stream_persists_after_completion(
    build_chat_client: ChatClientFactory, db_session: AsyncSession
) -> None:
    async with build_chat_client(fake_models()) as client:
        session_id = await new_thread(client)
        await _collect(client, session_id, "Hey there.")

    messages = await MessageRepository(db_session).list_for_session(uuid.UUID(session_id))
    assert [m.role.value for m in messages] == ["user", "assistant"]
    assert messages[1].content == "Hello there."
    assert messages[1].meta["incomplete"] is False


class _HangingSynth(FakeChatModel):
    """Streams one delta then hangs, so a mid-stream disconnect is deterministic."""

    async def stream_events(
        self,
        messages: Sequence[Message],
        *,
        temperature: float = 0.2,
        max_tokens: int | None = None,
    ) -> AsyncIterator[StreamEvent]:
        yield TextDelta("partial")
        await asyncio.Event().wait()  # never completes; cancelled on disconnect


async def test_stream_disconnect_persists_incomplete(
    db_session: AsyncSession, session_provider: Any
) -> None:
    # Drive stream_chat directly and abort mid-stream to simulate a client
    # disconnect; the shielded finalize must still persist a marked-incomplete pair.
    session_id = await _own_thread(db_session)
    models = fake_models()
    models.models["synth"] = _HangingSynth(role="synth")
    settings = Settings(llm_mode="fake", tavily_mode="fake", kb_embedder="local")
    deps = build_real_deps(
        settings,
        models,
        None,
        session_provider=session_provider,
        retriever=None,
        tavily=FakeTavilyClient(),
    )
    pipeline = build_graph(deps)

    generator = stream_chat(
        pipeline=pipeline,
        session_provider=session_provider,
        cag=None,
        settings=settings,
        session_id=session_id,
        message="Hey there.",
        context=RequestContext(session_id=session_id),
    )
    first = await generator.__anext__()  # routing
    second = await generator.__anext__()  # partial delta
    assert "routing" in first
    assert "delta" in second
    assert isinstance(generator, AsyncGenerator)
    await generator.aclose()  # simulate disconnect before completion

    messages = await MessageRepository(db_session).list_for_session(session_id)
    assert [m.role.value for m in messages] == ["user", "assistant"]
    assert messages[1].meta["incomplete"] is True
    assert messages[1].content == "partial"


async def test_stream_reports_a_model_outage_and_saves_nothing(
    build_chat_client: ChatClientFactory, db_session: AsyncSession
) -> None:
    down = FakeChatModel(role="synth", failures=99, failure=LLMTimeoutError("down"))
    async with build_chat_client(fake_models(synth=down)) as client:
        session_id = await new_thread(client)
        raw = await _collect(client, session_id, "Hello")
    assert _event_names(raw) == ["routing", "error"]
    assert "assistant_unavailable" in raw
    assert await MessageRepository(db_session).count_for_session(uuid.UUID(session_id)) == 0
