"""End-to-end decision-graph tests driven by the fake LLM (no keys, no network)."""

from __future__ import annotations

import asyncio
import uuid
from dataclasses import replace
from typing import Any

import pytest

from sahana_api.cag.cache import CagCandidate
from sahana_api.config import Settings
from sahana_api.graph.pipeline import PipelineDeps, build_graph, run_pipeline
from sahana_api.graph.schemas import Route, Verdict
from sahana_api.graph.state import RequestContext
from sahana_api.graph.tools import StubSynthesizer, ToolRegistry, ToolRequest, ToolResult
from sahana_api.llm.base import LLMTimeoutError
from sahana_api.llm.fake import FakeChatModel
from sahana_api.llm.registry import ModelRegistry

_FAN_OUT = {"guardrail", "router", "cag", "patient_lookup", "memory_recall"}
_IN_SCOPE = {"in_scope": True, "category": "logistics", "reason": "hospital"}
_OFF_TOPIC = {"in_scope": False, "category": "off_topic", "reason": "general knowledge"}


def _route_payload(route: str, confidence: float) -> dict[str, Any]:
    return {
        "route": route,
        "confidence": confidence,
        "reason": "r",
        "needs_patient_identity": False,
    }


class _RecordingTool:
    """A tool handler that records each invocation, to assert tools do/don't fire."""

    def __init__(self, route: Route, log: list[Route]) -> None:
        self.route = route
        self._log = log

    async def run(self, request: ToolRequest) -> ToolResult:
        self._log.append(self.route)
        return ToolResult(route=self.route, payload="recorded", metadata={"stub": True})


def _recording_registry(log: list[Route]) -> ToolRegistry:
    return ToolRegistry({route: _RecordingTool(route, log) for route in Route})


class _StubCag:
    """A stand-in cache exposing only ``peek`` (what the cag node needs)."""

    def __init__(self, candidate: CagCandidate | None) -> None:
        self._candidate = candidate

    async def peek(self, question: str) -> CagCandidate | None:
        return self._candidate


def _deps(
    guardrail: dict[str, Any],
    router: dict[str, Any],
    *,
    cag: Any = None,
    tool_log: list[Route] | None = None,
    settings: Settings | None = None,
) -> PipelineDeps:
    resolved = settings if settings is not None else Settings(llm_mode="fake")
    models = ModelRegistry(
        {
            "guardrail": FakeChatModel(role="guardrail", structured_payload=guardrail),
            "router": FakeChatModel(role="router", structured_payload=router),
            "synth": FakeChatModel(role="synth"),
        }
    )
    tools = _recording_registry(tool_log) if tool_log is not None else _recording_registry([])
    return PipelineDeps(
        models=models, tools=tools, synth=StubSynthesizer(), cag=cag, settings=resolved
    )


async def test_out_of_scope_refuses_and_fires_no_tool() -> None:
    log: list[Route] = []
    # Even with a strong cache candidate, out-of-scope refuses (precedence).
    candidate = CagCandidate(answer="cached", route="rag", score=0.99, expired=False)
    deps = _deps(_OFF_TOPIC, _route_payload("rag", 0.9), cag=_StubCag(candidate), tool_log=log)

    result = await run_pipeline(build_graph(deps), "Weather in Paris?", RequestContext())

    assert result.verdict is Verdict.OUT_OF_SCOPE
    assert result.route is None
    assert result.answer == deps.settings.refusal_message
    assert log == []  # no tool fired


async def test_gated_cache_hit_serves_without_tool() -> None:
    log: list[Route] = []
    candidate = CagCandidate(
        answer="Cached hospital answer.",
        route="rag",
        score=0.98,
        expired=False,
        citations=("Visiting Hours",),
    )
    deps = _deps(_IN_SCOPE, _route_payload("rag", 0.9), cag=_StubCag(candidate), tool_log=log)

    result = await run_pipeline(build_graph(deps), "What are the visiting hours?", RequestContext())

    assert result.verdict is Verdict.CACHE_HIT
    assert result.answer == "Cached hospital answer."
    assert result.citations == ["Visiting Hours"]
    assert log == []  # tools never fire on a cache hit


async def test_proceed_runs_the_routers_tool() -> None:
    log: list[Route] = []
    deps = _deps(_IN_SCOPE, _route_payload("rag", 0.9), cag=_StubCag(None), tool_log=log)

    result = await run_pipeline(build_graph(deps), "Describe skin inspection.", RequestContext())

    assert result.verdict is Verdict.PROCEED
    assert result.route is Route.RAG
    assert log == [Route.RAG]
    assert "recorded" in result.answer


async def test_non_allowlisted_cache_route_proceeds_instead() -> None:
    log: list[Route] = []
    # A high-scoring candidate stored under crm must not be served.
    candidate = CagCandidate(answer="secret", route="crm", score=0.99, expired=False)
    deps = _deps(_IN_SCOPE, _route_payload("direct", 0.9), cag=_StubCag(candidate), tool_log=log)

    result = await run_pipeline(build_graph(deps), "Say hello.", RequestContext())

    assert result.verdict is Verdict.PROCEED
    assert result.route is Route.DIRECT
    assert log == [Route.DIRECT]


async def test_low_confidence_falls_back_to_default_route() -> None:
    log: list[Route] = []
    deps = _deps(_IN_SCOPE, _route_payload("crm", 0.2), cag=_StubCag(None), tool_log=log)

    result = await run_pipeline(build_graph(deps), "Ambiguous question.", RequestContext())

    assert result.verdict is Verdict.PROCEED
    assert result.route is Route.RAG
    assert log == [Route.RAG]


async def test_trace_is_populated_and_pii_free() -> None:
    log: list[Route] = []
    patient_id = uuid.uuid4()
    session_id = uuid.uuid4()
    question = "What are the visiting hours for ward 5?"
    deps = _deps(_IN_SCOPE, _route_payload("rag", 0.9), cag=_StubCag(None), tool_log=log)

    result = await run_pipeline(
        build_graph(deps),
        question,
        RequestContext(session_id=session_id, patient_id=patient_id),
    )

    nodes = {entry.node for entry in result.trace}
    assert nodes == {*_FAN_OUT, "decide", "tool"}

    serialized = " ".join(f"{entry.node}:{entry.data}" for entry in result.trace)
    assert str(patient_id) not in serialized
    assert str(session_id) not in serialized
    assert question not in serialized


class _SlowRouter(FakeChatModel):
    """A router that never answers, so only an early stop can end the turn."""

    async def complete_structured(self, *args: Any, **kwargs: Any) -> Any:
        await asyncio.Event().wait()


@pytest.mark.parametrize(
    ("question", "guardrail", "cached", "verdict"),
    [
        ("Weather in Paris?", _OFF_TOPIC, False, Verdict.OUT_OF_SCOPE),
        ("What are the visiting hours?", _IN_SCOPE, True, Verdict.CACHE_HIT),
        ("My father collapsed", _IN_SCOPE, False, Verdict.EMERGENCY),
        ("My tooth hurts so much", {**_IN_SCOPE, "emergency": True}, False, Verdict.EMERGENCY),
    ],
)
async def test_the_router_is_not_waited_for_once_the_outcome_is_known(
    question: str, guardrail: dict[str, Any], cached: bool, verdict: Verdict
) -> None:
    candidate = CagCandidate(answer="cached", route="rag", score=0.99, expired=False)
    deps = _deps(guardrail, _route_payload("rag", 0.9), cag=_StubCag(candidate if cached else None))
    deps.models.models["router"] = _SlowRouter(role="router")

    async with asyncio.timeout(2):
        result = await run_pipeline(build_graph(deps), question, RequestContext())

    assert result.verdict is verdict
    router = next(entry for entry in result.trace if entry.node == "router")
    assert router.data == {"stopped_early": True}


async def test_an_emergency_outranks_a_cached_answer_and_the_scope_verdict() -> None:
    log: list[Route] = []
    candidate = CagCandidate(answer="cached", route="rag", score=0.99, expired=False)
    deps = _deps(_OFF_TOPIC, _route_payload("rag", 0.9), cag=_StubCag(candidate), tool_log=log)
    result = await run_pipeline(build_graph(deps), "I can't breathe", RequestContext())
    assert result.verdict is Verdict.EMERGENCY
    assert "1990" in result.answer
    assert log == []


async def test_a_router_failure_falls_back_to_the_handbook() -> None:
    log: list[Route] = []
    deps = _deps(_IN_SCOPE, _route_payload("crm", 0.9), tool_log=log)
    deps.models.models["router"] = FakeChatModel(
        role="router", failures=99, failure=LLMTimeoutError("down")
    )
    result = await run_pipeline(build_graph(deps), "Where is the lab?", RequestContext())
    assert result.route is Route.RAG
    assert log == [Route.RAG]


async def test_tools_search_with_the_rewritten_follow_up() -> None:
    asked: list[str] = []

    class _Tool:
        route = Route.RAG

        async def run(self, request: ToolRequest) -> ToolResult:
            asked.append(request.question)
            return ToolResult(route=Route.RAG, payload="p", metadata={"stub": True})

    router = _route_payload("rag", 0.9) | {"standalone_question": "ICU visiting hours on Sunday"}
    deps = _deps(_IN_SCOPE, router)
    deps = replace(deps, tools=ToolRegistry({Route.RAG: _Tool()}))
    await run_pipeline(build_graph(deps), "And on Sundays?", RequestContext())
    assert asked == ["ICU visiting hours on Sunday"]
