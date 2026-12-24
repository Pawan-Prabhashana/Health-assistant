"""Structured classifier outputs and the decision verdict."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field


class Route(StrEnum):
    """A tool path the router may choose. Refusal is the guardrail's job, not a route."""

    CRM = "crm"
    RAG = "rag"
    DIRECT = "direct"
    WEB_SEARCH = "web_search"


class Verdict(StrEnum):
    """The single decision emitted by ``decide_node``."""

    EMERGENCY = "emergency"
    OUT_OF_SCOPE = "out_of_scope"
    CACHE_HIT = "cache_hit"
    PROCEED = "proceed"


class GuardrailVerdict(BaseModel):
    """Whether a message is within scope, and whether it needs urgent help instead."""

    in_scope: bool = Field(description="True if the message belongs in a hospital assistant.")
    emergency: bool = Field(
        default=False,
        description="True if someone may need urgent medical help or may harm themselves now.",
    )
    category: str = Field(
        description="Short category label, e.g. 'clinical', 'logistics', 'off_topic'."
    )
    reason: str = Field(description="Brief justification, free of personal data.")


class RouteDecision(BaseModel):
    """The router's choice among the four tool paths."""

    route: Route = Field(description="The tool path best suited to answer the message.")
    confidence: float = Field(ge=0.0, le=1.0, description="Confidence in the chosen route.")
    reason: str = Field(description="Brief justification, free of personal data.")
    needs_patient_identity: bool = Field(
        description="True when answering requires the caller's own patient record."
    )
    standalone_question: str | None = Field(
        default=None,
        max_length=500,
        description=(
            "A complete English version of the message, for a follow-up or a message in "
            "another language. Null when the message is English and already stands alone."
        ),
    )
