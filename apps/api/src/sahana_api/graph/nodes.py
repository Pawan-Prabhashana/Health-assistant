"""Node factories for the decision graph.

Each factory binds a node to its dependencies. Every node adds one entry to the
trace, with its own timing and no personal data.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import replace
from time import perf_counter
from typing import Any

from openai import OpenAIError

from sahana_api.cag.cache import CagCache
from sahana_api.config import Settings
from sahana_api.graph.context import RequestContext, TraceEntry
from sahana_api.graph.decide import cache_gate, decide
from sahana_api.graph.prompts import GUARDRAIL_SYSTEM, ROUTER_SYSTEM
from sahana_api.graph.safety import Alert, message_for, screen
from sahana_api.graph.schemas import GuardrailVerdict, Route, RouteDecision
from sahana_api.graph.state import GraphState
from sahana_api.graph.tools import ToolRegistry, ToolRequest
from sahana_api.llm.base import LLMError, Message
from sahana_api.llm.registry import ModelRegistry
from sahana_api.logging import get_logger
from sahana_api.memory.recall import SessionProvider, recall
from sahana_api.memory.types import MemoryContext, memory_to_messages
from sahana_api.repositories.patients import PatientRepository
from sahana_api.text import language_of
from sahana_api.translations import translate

_logger = get_logger("sahana_api.graph")

Node = Callable[[GraphState], Awaitable[GraphState]]


def _elapsed(started: float) -> float:
    return round((perf_counter() - started) * 1000, 1)


def make_guardrail_node(models: ModelRegistry) -> Node:
    """Screen for emergencies, then classify whether the message is in scope.

    The keyword screen runs first and needs no model. A model failure here is not
    hidden: without a scope decision the turn fails with a clear error.
    """

    async def guardrail_node(state: GraphState) -> GraphState:
        started = perf_counter()
        turn = state["turn"]
        alert = screen(state["question"])
        if alert is not None:
            turn.settle()
            entry = TraceEntry(
                "guardrail", {"emergency": True, "source": "keyword_screen"}, _elapsed(started)
            )
            verdict = GuardrailVerdict(
                in_scope=True, emergency=True, category=alert.value, reason="keyword screen"
            )
            return {"guardrail": verdict, "alert": alert, "trace": [entry]}

        history = await turn.history()
        completion = await models.get_model("guardrail").complete_structured(
            [Message("system", GUARDRAIL_SYSTEM), *history, Message("user", state["question"])],
            GuardrailVerdict,
        )
        verdict = completion.value
        if verdict.emergency or not verdict.in_scope:
            turn.settle()
        entry = TraceEntry(
            "guardrail",
            {
                "in_scope": verdict.in_scope,
                "emergency": verdict.emergency,
                "category": verdict.category,
            },
            _elapsed(started),
        )
        alert = Alert.CRISIS if verdict.category.lower() == Alert.CRISIS else Alert.MEDICAL
        return {
            "guardrail": verdict,
            "alert": alert if verdict.emergency else None,
            "trace": [entry],
        }

    return guardrail_node


def make_router_node(models: ModelRegistry) -> Node:
    """Choose a tool path, stopping early if another task settles the turn."""

    async def router_node(state: GraphState) -> GraphState:
        started = perf_counter()
        turn = state["turn"]

        async def classify() -> RouteDecision:
            history = await turn.history()
            completion = await models.get_model("router").complete_structured(
                [Message("system", ROUTER_SYSTEM), *history, Message("user", state["question"])],
                RouteDecision,
            )
            return completion.value

        try:
            decision = await turn.unless_settled(classify())
        except (LLMError, OpenAIError) as exc:
            _logger.warning("graph.router.failed", error=type(exc).__name__)
            entry = TraceEntry("router", {"failed": True}, _elapsed(started))
            return {"route": None, "trace": [entry]}

        if decision is None:
            entry = TraceEntry("router", {"stopped_early": True}, _elapsed(started))
            return {"route": None, "trace": [entry]}
        entry = TraceEntry(
            "router",
            {
                "route": decision.route.value,
                "confidence": round(decision.confidence, 2),
                "rewrote_follow_up": decision.standalone_question is not None,
            },
            _elapsed(started),
        )
        return {"route": decision, "trace": [entry]}

    return router_node


def make_cag_node(cag: CagCache | None, settings: Settings) -> Node:
    """Peek at the nearest cached answer. Gating is repeated at the fan-in."""

    async def cag_node(state: GraphState) -> GraphState:
        started = perf_counter()
        if cag is None:
            return {"cag": None, "trace": [TraceEntry("cag", {"available": False})]}
        candidate = await cag.peek(state["question"])
        data: dict[str, Any] = {"candidate": candidate is not None}
        if candidate is not None:
            data |= {"score": round(candidate.score, 3)}
            servable, why = cache_gate(
                candidate,
                None,
                threshold=settings.cag_similarity_threshold,
                cacheable_routes=settings.cag_cacheable_routes,
                policy=settings.cag_route_match_policy,
            )
            data |= {"gate": why}
            if servable:
                state["turn"].settle()
        return {"cag": candidate, "trace": [TraceEntry("cag", data, _elapsed(started))]}

    return cag_node


def make_decide_node(settings: Settings) -> Node:
    """Fan the results into one verdict with pure logic."""

    fallback = Route(settings.router_fallback_route)

    async def decide_node(state: GraphState) -> GraphState:
        outcome = decide(
            state.get("guardrail"),
            state.get("route"),
            state.get("cag"),
            threshold=settings.cag_similarity_threshold,
            cacheable_routes=settings.cag_cacheable_routes,
            min_confidence=settings.router_min_confidence,
            fallback_route=fallback,
            route_match_policy=settings.cag_route_match_policy,
        )
        entry = TraceEntry(
            "decide",
            {
                "verdict": outcome.verdict.value,
                "branch": outcome.branch,
                "route": outcome.route.value if outcome.route is not None else None,
            },
        )
        return {"verdict": outcome.verdict, "route_taken": outcome.route, "trace": [entry]}

    return decide_node


def make_refusal_node(refusal_message: str) -> Node:
    """Serve the templated refusal. No model, no tools."""

    async def refusal_node(state: GraphState) -> GraphState:
        answer = translate(refusal_message, language_of(state["question"]))
        return {"answer": answer, "trace": [TraceEntry("refusal")]}

    return refusal_node


def make_emergency_node() -> Node:
    """Serve the fixed emergency or crisis message. No model, no tools."""

    async def emergency_node(state: GraphState) -> GraphState:
        alert = state.get("alert") or Alert.MEDICAL
        entry = TraceEntry("emergency", {"alert": alert.value})
        answer = translate(message_for(alert), language_of(state["question"]))
        return {"answer": answer, "trace": [entry]}

    return emergency_node


def make_cached_answer_node() -> Node:
    """Serve the cached answer with the sources it was grounded on."""

    async def cached_answer_node(state: GraphState) -> GraphState:
        candidate = state.get("cag")
        return {
            "answer": candidate.answer if candidate is not None else "",
            "citations": list(candidate.citations) if candidate is not None else [],
            "trace": [TraceEntry("cached_answer")],
        }

    return cached_answer_node


def make_tool_node(tools: ToolRegistry, fallback_route: Route) -> Node:
    """Run the chosen route's tool. Synthesis happens in the pipeline layer, so the
    same result can be answered in one response or streamed."""

    async def tool_node(state: GraphState) -> GraphState:
        started = perf_counter()
        route = state.get("route_taken") or fallback_route
        decision = state.get("route")
        question = state["question"]
        if decision is not None and decision.standalone_question:
            question = decision.standalone_question
        context = RequestContext(
            session_id=state["context"].session_id,
            patient_id=state.get("resolved_patient_id"),
        )
        language = language_of(state["question"])
        result = await tools.get(route).run(ToolRequest(question, context, language))
        # Only fixed replies are in the catalogue, so passages pass through unchanged.
        result = replace(result, payload=translate(result.payload, language))
        entry = TraceEntry(
            "tool",
            {
                "route": result.route.value,
                "status": str(result.metadata.get("status", "ok")),
                "sources": len(result.citations),
            },
            _elapsed(started),
        )
        # The tool that answered can differ from the one the router chose.
        return {"tool_result": result, "route_taken": result.route, "trace": [entry]}

    return tool_node


def make_patient_lookup_node(session_provider: SessionProvider | None) -> Node:
    """Confirm the signed-in patient still exists before any record is read."""

    async def patient_lookup_node(state: GraphState) -> GraphState:
        started = perf_counter()
        patient_id = state["context"].patient_id
        resolved = None
        if patient_id is not None and session_provider is not None:
            async with session_provider() as session:
                patient = await PatientRepository(session).get_by_id(patient_id)
                resolved = patient.id if patient is not None else None
        entry = TraceEntry("patient_lookup", {"signed_in": resolved is not None}, _elapsed(started))
        return {"resolved_patient_id": resolved, "trace": [entry]}

    return patient_lookup_node


def make_memory_recall_node(session_provider: SessionProvider | None, recall_turns: int) -> Node:
    """Recall the summary and recent messages, and share them with the classifiers."""

    async def memory_recall_node(state: GraphState) -> GraphState:
        started = perf_counter()
        turn = state["turn"]
        session_id = state["context"].session_id
        memory = MemoryContext()
        try:
            if session_id is not None and session_provider is not None:
                memory = await recall(session_provider, session_id, recall_turns=recall_turns)
        finally:
            # Always publish, or a failed recall would leave the classifiers waiting.
            turn.publish_history(memory_to_messages(memory))
        entry = TraceEntry(
            "memory_recall",
            {"messages": len(memory.turns), "has_summary": memory.summary is not None},
            _elapsed(started),
        )
        return {"memory": memory, "trace": [entry]}

    return memory_recall_node
