"""The backup model takes over when a provider refuses, and the first gets its turn back."""

from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from typing import Any

import httpx
import pytest
from openai import APIStatusError

from sahana_api.graph.schemas import RouteDecision
from sahana_api.llm.base import (
    LLMTimeoutError,
    Message,
    StreamCompleted,
    StreamEvent,
    TextDelta,
)
from sahana_api.llm.fake import FakeChatModel
from sahana_api.llm.fallback import FallbackChatModel
from sahana_api.llm.registry import ModelRegistry
from tests.conftest import ChatClientFactory
from tests.support import ask, fake_models, new_thread, route_payload

_ASK = [Message("user", "q")]


class _Clock:
    now = 0.0

    def __call__(self) -> float:
        return self.now


def _refusal(status: int) -> APIStatusError:
    request = httpx.Request("POST", "https://provider.example")
    return APIStatusError("no", response=httpx.Response(status, request=request), body=None)


class _Refusing(FakeChatModel):
    """A provider that answers every call with an HTTP error."""

    def __init__(self, status: int) -> None:
        super().__init__(role="synth", text="primary")
        self.status = status
        self.attempts = 0

    def _maybe_refuse(self) -> None:
        self.attempts += 1
        if self.status:
            raise _refusal(self.status)

    async def complete(self, *args: Any, **kwargs: Any) -> Any:
        self._maybe_refuse()
        return await super().complete(*args, **kwargs)

    async def complete_structured(self, *args: Any, **kwargs: Any) -> Any:
        self._maybe_refuse()
        return await super().complete_structured(*args, **kwargs)

    async def stream_events(
        self,
        messages: Sequence[Message],
        *,
        temperature: float = 0.2,
        max_tokens: int | None = None,
    ) -> AsyncIterator[StreamEvent]:
        self._maybe_refuse()
        yield TextDelta("primary")
        yield StreamCompleted(usage=None)


@pytest.mark.parametrize(("status", "pause"), [(402, 600), (401, 600), (429, 20), (503, 20)])
async def test_backup_answers_and_the_primary_is_left_alone_for_a_while(
    status: int, pause: int
) -> None:
    clock = _Clock()
    primary = _Refusing(status)
    model = FallbackChatModel(
        "synth", primary, FakeChatModel(role="synth", text="backup"), clock=clock
    )
    assert (await model.complete(_ASK)).text == "backup"
    assert (await model.complete(_ASK)).text == "backup"
    assert primary.attempts == 1

    clock.now = pause + 1
    primary.status = 0
    assert (await model.complete(_ASK)).text == "primary"


async def test_streams_and_classifiers_switch_too() -> None:
    backup = FakeChatModel(
        role="router", stream_tokens=["back", "up"], structured_payload=route_payload("rag")
    )
    model = FallbackChatModel("router", _Refusing(402), backup)
    text = "".join([piece async for piece in model.stream(_ASK)])
    assert text == "backup"
    decision = await FallbackChatModel("router", _Refusing(429), backup).complete_structured(
        _ASK, RouteDecision
    )
    assert decision.value.route == "rag"


async def test_a_stream_that_has_started_is_not_restarted() -> None:
    class _Breaks(_Refusing):
        async def stream_events(self, *args: Any, **kwargs: Any) -> AsyncIterator[StreamEvent]:
            yield TextDelta("Half")
            raise LLMTimeoutError("cut off")

    model = FallbackChatModel("synth", _Breaks(0), FakeChatModel(role="synth"))
    received = []
    with pytest.raises(LLMTimeoutError):
        async for piece in model.stream(_ASK):
            received.append(piece)
    assert received == ["Half"]


@pytest.mark.pg
async def test_a_writer_without_credit_does_not_stop_the_chat(
    build_chat_client: ChatClientFactory,
) -> None:
    models: ModelRegistry = fake_models()
    models.models["synth"] = FallbackChatModel(
        "synth", _Refusing(402), FakeChatModel(role="synth", text="Hello from the backup.")
    )
    async with build_chat_client(models) as client:
        body = await ask(client, await new_thread(client), "Hey there")
    assert body["answer"] == "Hello from the backup."
