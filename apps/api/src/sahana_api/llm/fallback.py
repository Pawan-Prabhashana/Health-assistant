"""A model with a stand-in for when its provider cannot answer."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable, Sequence
from time import monotonic

from openai import APIStatusError, OpenAIError
from pydantic import BaseModel

from sahana_api.llm.base import (
    ChatModel,
    Completion,
    LLMError,
    Message,
    Role,
    StreamEvent,
    StructuredCompletion,
)
from sahana_api.logging import get_logger

_logger = get_logger("sahana_api.llm.fallback")

# How long to leave the first model alone after a failure. An account problem, such
# as a bad key or no credit, will not fix itself in seconds.
_ACCOUNT_STATUSES = frozenset({401, 402, 403, 404})
_ACCOUNT_PAUSE_SECONDS = 600.0
_BRIEF_PAUSE_SECONDS = 20.0


class FallbackChatModel(ChatModel):
    """Uses ``primary``, and ``backup`` while the primary is failing."""

    def __init__(
        self,
        role: Role,
        primary: ChatModel,
        backup: ChatModel,
        *,
        clock: Callable[[], float] = monotonic,
    ) -> None:
        self._role = role
        self.primary = primary
        self.backup = backup
        self._clock = clock
        self._paused_until = 0.0

    @property
    def model(self) -> str:
        return self.primary.model

    def _paused(self) -> bool:
        return self._clock() < self._paused_until

    def _pause(self, exc: Exception) -> None:
        status = exc.status_code if isinstance(exc, APIStatusError) else None
        pause = _ACCOUNT_PAUSE_SECONDS if status in _ACCOUNT_STATUSES else _BRIEF_PAUSE_SECONDS
        self._paused_until = self._clock() + pause
        _logger.warning(
            "llm.fallback",
            role=self._role,
            model=self.primary.model,
            backup=self.backup.model,
            error=type(exc).__name__,
            status=status,
            pause_s=pause,
        )

    async def complete(
        self,
        messages: Sequence[Message],
        *,
        temperature: float = 0.2,
        max_tokens: int | None = None,
    ) -> Completion:
        if not self._paused():
            try:
                return await self.primary.complete(
                    messages, temperature=temperature, max_tokens=max_tokens
                )
            except (LLMError, OpenAIError) as exc:
                self._pause(exc)
        return await self.backup.complete(messages, temperature=temperature, max_tokens=max_tokens)

    async def complete_structured[T: BaseModel](
        self,
        messages: Sequence[Message],
        schema: type[T],
        *,
        temperature: float = 0.0,
        max_tokens: int | None = None,
    ) -> StructuredCompletion[T]:
        if not self._paused():
            try:
                return await self.primary.complete_structured(
                    messages, schema, temperature=temperature, max_tokens=max_tokens
                )
            except (LLMError, OpenAIError) as exc:
                self._pause(exc)
        return await self.backup.complete_structured(
            messages, schema, temperature=temperature, max_tokens=max_tokens
        )

    async def stream_events(
        self,
        messages: Sequence[Message],
        *,
        temperature: float = 0.2,
        max_tokens: int | None = None,
    ) -> AsyncIterator[StreamEvent]:
        """Switch only before the first event, so a reader never sees two half answers."""
        if not self._paused():
            started = False
            try:
                async for event in self.primary.stream_events(
                    messages, temperature=temperature, max_tokens=max_tokens
                ):
                    started = True
                    yield event
                return
            except (LLMError, OpenAIError) as exc:
                self._pause(exc)
                if started:
                    raise
        async for event in self.backup.stream_events(
            messages, temperature=temperature, max_tokens=max_tokens
        ):
            yield event

    async def aclose(self) -> None:
        """Close both underlying clients."""
        for model in (self.primary, self.backup):
            close = getattr(model, "aclose", None)
            if close is not None:
                await close()
