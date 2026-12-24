"""Helpers shared by the endpoint and pipeline tests."""

from __future__ import annotations

import uuid
from typing import Any

from httpx import AsyncClient

from sahana_api.llm.fake import FakeChatModel
from sahana_api.llm.registry import ModelRegistry

IN_SCOPE = {"in_scope": True, "category": "logistics", "reason": "hospital"}
OFF_TOPIC = {"in_scope": False, "category": "off_topic", "reason": "general"}


def route_payload(
    route: str, confidence: float = 0.9, standalone: str | None = None
) -> dict[str, Any]:
    return {
        "route": route,
        "confidence": confidence,
        "reason": "r",
        "needs_patient_identity": route == "crm",
        "standalone_question": standalone,
    }


def fake_models(
    *,
    guardrail: dict[str, Any] = IN_SCOPE,
    route: str = "direct",
    synth_text: str = "Answer.",
    synth: FakeChatModel | None = None,
) -> ModelRegistry:
    """Scripted models: one guardrail verdict, one route, one reply."""
    return ModelRegistry(
        {
            "guardrail": FakeChatModel(
                role="guardrail",
                structured_by_schema={
                    "GuardrailVerdict": guardrail,
                    "RelevanceGrades": {"grades": [{"index": 0, "relevant": True}]},
                },
            ),
            "router": FakeChatModel(role="router", structured_payload=route_payload(route)),
            "synth": synth
            or FakeChatModel(role="synth", text=synth_text, stream_tokens=["Hello", " there."]),
        }
    )


def new_phone() -> str:
    """A distinct valid Sri Lankan mobile number."""
    return f"+9477{uuid.uuid4().int % 10_000_000:07d}"


async def sign_in(client: AsyncClient, phone: str, name: str | None = None) -> dict[str, Any]:
    """Complete the one-time-code flow and return the patient."""
    code = (await client.post("/auth/code", json={"phone": phone})).json()["demo_code"]
    response = await client.post(
        "/auth/verify", json={"phone": phone, "code": code, "full_name": name}
    )
    assert response.status_code == 200, response.text
    patient: dict[str, Any] = response.json()
    return patient


async def new_thread(client: AsyncClient) -> str:
    response = await client.post("/sessions", json={})
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


async def ask(client: AsyncClient, thread_id: str, message: str) -> dict[str, Any]:
    response = await client.post("/chat", json={"session_id": thread_id, "message": message})
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body
