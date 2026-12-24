"""Turns a tool result into the reply, in one response or as a stream.

Sources and the record table come from the tool result; the model never supplies
them. Fixed replies and patient records skip the model entirely.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Sequence

from sahana_api.graph.schemas import Route
from sahana_api.graph.tools import SynthesisResult, SynthStreamEnd, ToolResult
from sahana_api.llm.base import (
    ChatModel,
    LLMResponseError,
    Message,
    ProviderNotConfiguredError,
    TextDelta,
    Usage,
)
from sahana_api.tools.prompts import CONCIERGE_SYSTEM, GROUNDED_SYSTEM

# Tool results whose payload is already the finished reply.
_FINISHED_STATUSES = frozenset({"record", "sign_in_required", "not_found", "unavailable"})

QUESTION_LABEL = "Question:\n"
CONTEXT_LABEL = "\n\nContext:\n"


def is_finished(result: ToolResult) -> bool:
    return str(result.metadata.get("status", "")) in _FINISHED_STATUSES


def system_prompt(route: Route, hospital: str) -> str:
    template = CONCIERGE_SYSTEM if route is Route.DIRECT else GROUNDED_SYSTEM
    return template.replace("{hospital}", hospital)


def _user_message(question: str, result: ToolResult) -> str:
    if result.route is Route.DIRECT:
        return question
    return f"{QUESTION_LABEL}{question}{CONTEXT_LABEL}{result.payload}"


class CompletingSynthesizer:
    """Synthesizer over a ``ChatModel``."""

    def __init__(self, model: ChatModel | None, hospital: str) -> None:
        self._model = model
        self._hospital = hospital

    def _messages(
        self, question: str, result: ToolResult, history: Sequence[Message] | None
    ) -> list[Message]:
        return [
            Message("system", system_prompt(result.route, self._hospital)),
            *(history or []),
            Message("user", _user_message(question, result)),
        ]

    def _require_model(self) -> ChatModel:
        if self._model is None:
            raise ProviderNotConfiguredError("no model configured for role 'synth'")
        return self._model

    @staticmethod
    def _result(answer: str, result: ToolResult, usage: Usage | None = None) -> SynthesisResult:
        if not answer.strip():
            raise LLMResponseError("the model returned an empty reply")
        return SynthesisResult(
            answer=answer.strip(),
            citations=list(result.citations),
            structured=result.structured,
            usage=usage,
        )

    async def synthesize(
        self,
        question: str,
        result: ToolResult,
        *,
        history: Sequence[Message] | None = None,
    ) -> SynthesisResult:
        if is_finished(result):
            return self._result(result.payload, result)
        completion = await self._require_model().complete(self._messages(question, result, history))
        return self._result(completion.text, result, completion.usage)

    async def stream(
        self,
        question: str,
        result: ToolResult,
        *,
        history: Sequence[Message] | None = None,
    ) -> AsyncIterator[str | SynthStreamEnd]:
        """Yield text deltas, then a :class:`SynthStreamEnd` with the full result."""
        if is_finished(result):
            yield SynthStreamEnd(self._result(result.payload, result))
            return

        pieces: list[str] = []
        usage = None
        model = self._require_model()
        async for event in model.stream_events(self._messages(question, result, history)):
            if isinstance(event, TextDelta):
                pieces.append(event.text)
                yield event.text
            else:
                usage = event.usage
        yield SynthStreamEnd(self._result("".join(pieces), result, usage))
