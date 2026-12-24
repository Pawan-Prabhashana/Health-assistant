"""Leaf types shared by the graph state and the tool layer."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class StructuredTable:
    """A column/row table rendered by an authoritative tool (the CRM reply)."""

    columns: list[str]
    rows: list[list[str]]


@dataclass(frozen=True)
class RequestContext:
    """Caller context for a chat turn.

    ``patient_id`` comes from the verified session cookie, never from the request
    body. It is ``None`` for a guest.
    """

    session_id: uuid.UUID | None = None
    patient_id: uuid.UUID | None = None


@dataclass(frozen=True)
class TraceEntry:
    """One node's contribution to the reasoning trace, free of personal data."""

    node: str
    data: dict[str, Any] = field(default_factory=dict)
    ms: float | None = None
