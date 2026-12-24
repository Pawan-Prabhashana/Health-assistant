"""Graph state schema.

The five fan-out nodes write distinct keys, so their concurrent writes never
conflict. The one shared key, ``trace``, merges through an additive reducer. The
trace is shown in the interface and logged, so it must never carry personal data.
"""

from __future__ import annotations

import operator
import uuid
from typing import Annotated, TypedDict

from sahana_api.cag.cache import CagCandidate
from sahana_api.graph.context import RequestContext, StructuredTable, TraceEntry
from sahana_api.graph.safety import Alert
from sahana_api.graph.schemas import GuardrailVerdict, Route, RouteDecision, Verdict
from sahana_api.graph.tools import ToolResult
from sahana_api.graph.turn import Turn
from sahana_api.memory.types import MemoryContext

__all__ = [
    "CagCandidate",
    "GraphState",
    "MemoryContext",
    "RequestContext",
    "StructuredTable",
    "ToolResult",
    "TraceEntry",
]


class GraphState(TypedDict, total=False):
    """Shared state. ``total=False`` because nodes fill their keys as they run."""

    question: str
    context: RequestContext
    turn: Turn
    guardrail: GuardrailVerdict | None
    alert: Alert | None
    route: RouteDecision | None
    cag: CagCandidate | None
    resolved_patient_id: uuid.UUID | None
    memory: MemoryContext | None
    verdict: Verdict | None
    route_taken: Route | None
    tool_result: ToolResult | None
    answer: str | None
    citations: list[str]
    structured: StructuredTable | None
    trace: Annotated[list[TraceEntry], operator.add]
