"""Response models for the health and config endpoints."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class LivenessResponse(BaseModel):
    """Result of a liveness probe. Always cheap and dependency-free."""

    status: Literal["alive"] = "alive"


class Check(BaseModel):
    """The outcome of a single readiness dependency check."""

    name: str = Field(description="Stable identifier for the dependency, e.g. 'postgres'.")
    ok: bool = Field(description="Whether the dependency is currently healthy.")
    detail: str | None = Field(
        default=None,
        description="Optional human-readable context, typically set when 'ok' is false.",
    )


class ReadinessResponse(BaseModel):
    """Aggregate readiness state and the individual dependency checks."""

    ready: bool = Field(description="True only when every check reports ok.")
    checks: list[Check] = Field(
        default_factory=list,
        description="One entry per registered dependency check.",
    )


class Features(BaseModel):
    """Which capabilities this deployment has configured."""

    patient_records: bool
    knowledge_base: bool
    answer_cache: bool
    web_search: bool


class ConfigResponse(BaseModel):
    """Runtime configuration that is safe to show to any visitor."""

    app_name: str
    app_env: str
    version: str
    hospital_name: str
    hospital_timezone: str
    assistant_mode: Literal["live", "demo", "fake"] = Field(
        description="'demo' means replies come from the offline demo model."
    )
    features: Features
