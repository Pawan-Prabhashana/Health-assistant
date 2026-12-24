"""The synthesizer: prompts, sources, and replies that skip the model."""

from __future__ import annotations

import pytest

from sahana_api.graph.context import StructuredTable
from sahana_api.graph.safety import EMERGENCY_MESSAGE
from sahana_api.graph.schemas import Route
from sahana_api.graph.tools import ToolResult
from sahana_api.llm.base import LLMResponseError
from sahana_api.llm.fake import FakeChatModel
from sahana_api.tools.prompts import MEDICAL_SAFETY_POSTURE, NOT_FOUND_MESSAGE
from sahana_api.tools.synth import CompletingSynthesizer, system_prompt

_HOSPITAL = "Test Hospital"


def test_every_prompt_carries_the_safety_rules_and_the_hospital_name() -> None:
    for route in (Route.DIRECT, Route.RAG, Route.WEB_SEARCH):
        prompt = system_prompt(route, _HOSPITAL)
        assert MEDICAL_SAFETY_POSTURE in prompt
        assert EMERGENCY_MESSAGE in prompt
        assert _HOSPITAL in prompt
        assert "{hospital}" not in prompt


async def test_sources_come_from_the_tool_not_the_model() -> None:
    model = FakeChatModel(role="synth", text="Read https://invented.example for more.")
    tool_result = ToolResult(
        route=Route.RAG,
        payload="Obtain consent first.",
        citations=["Skin Inspection"],
        metadata={"status": "grounded", "source": "kb"},
    )
    result = await CompletingSynthesizer(model, _HOSPITAL).synthesize("How?", tool_result)
    assert result.citations == ["Skin Inspection"]
    assert "Obtain consent first." in model.complete_calls[0][-1].content


@pytest.mark.parametrize("status", ["record", "sign_in_required", "not_found", "unavailable"])
async def test_finished_replies_never_reach_the_model(status: str) -> None:
    model = FakeChatModel(role="synth", text="should not be used")
    table = StructuredTable(columns=["Name"], rows=[["Ada"]])
    result = await CompletingSynthesizer(model, _HOSPITAL).synthesize(
        "q",
        ToolResult(
            route=Route.CRM,
            payload=NOT_FOUND_MESSAGE,
            structured=table,
            metadata={"status": status},
        ),
    )
    assert (result.answer, result.structured) == (NOT_FOUND_MESSAGE, table)
    assert model.complete_calls == []


async def test_an_empty_reply_is_an_error() -> None:
    synth = CompletingSynthesizer(FakeChatModel(role="synth", text="  "), _HOSPITAL)
    with pytest.raises(LLMResponseError):
        await synth.synthesize(
            "hi", ToolResult(route=Route.DIRECT, payload="", metadata={"status": "direct"})
        )
