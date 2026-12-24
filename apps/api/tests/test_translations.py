"""Fixed replies come back in the language of the question."""

from __future__ import annotations

import re

import httpx
import pytest
from openai import BadRequestError

from sahana_api.graph.safety import CRISIS_MESSAGE, EMERGENCY_MESSAGE
from sahana_api.llm.retry import is_transient
from sahana_api.text import language_of
from sahana_api.translations import _SINHALA, _TAMIL, translate
from tests.conftest import ChatClientFactory
from tests.support import OFF_TOPIC, ask, fake_models, new_phone, new_thread, sign_in


@pytest.mark.parametrize(
    ("text", "language"),
    [
        ("When is my appointment?", "en"),
        ("මගේ ඊළඟ හමුවීම කවදාද?", "si"),
        ("ICU එකට එන්න පුළුවන් කීයටද?", "si"),
        ("எனது அடுத்த சந்திப்பு எப்போது?", "ta"),
        ("mage appointment eka kawadada", "en"),
    ],
)
def test_language_of(text: str, language: str) -> None:
    assert language_of(text) == language


def test_both_languages_cover_the_same_replies_and_keep_every_number() -> None:
    assert _SINHALA.keys() == _TAMIL.keys()
    for catalogue in (_SINHALA, _TAMIL):
        for english, translated in catalogue.items():
            assert set(re.findall(r"\d+", english)) == set(re.findall(r"\d+", translated))


def test_a_reply_without_a_translation_stays_in_english() -> None:
    assert translate("Ward notice", "si") == "Ward notice"


def test_broken_json_from_groq_is_retried() -> None:
    response = httpx.Response(400, request=httpx.Request("POST", "https://api.groq.com"))
    broken = BadRequestError("x", response=response, body={"code": "json_validate_failed"})
    assert is_transient(broken)
    assert not is_transient(BadRequestError("x", response=response, body={"code": "other"}))


@pytest.mark.pg
async def test_a_sinhala_conversation(build_chat_client: ChatClientFactory) -> None:
    async with build_chat_client(fake_models(route="crm")) as client:
        thread = await new_thread(client)
        asked_to_sign_in = await ask(client, thread, "මගේ ඊළඟ හමුවීම කවදාද?")
        await sign_in(client, new_phone(), "Nimal")
        record = await ask(client, thread, "මගේ ඊළඟ හමුවීම කවදාද?")
        emergency = await ask(client, thread, "මට හුස්ම ගන්න බෑ")
    assert "දුරකථන අංකයෙන්" in asked_to_sign_in["answer"]
    assert record["answer"] == "ඔබට ඉදිරියට වෙන් කළ හමුවීම් කිසිවක් සටහන් වී නැහැ."
    assert record["structured"]["rows"][0][1] == "Nimal"
    assert emergency["answer"] == _SINHALA[EMERGENCY_MESSAGE]


@pytest.mark.pg
async def test_refusal_and_crisis_in_the_callers_language(
    build_chat_client: ChatClientFactory,
) -> None:
    async with build_chat_client(fake_models(guardrail=OFF_TOPIC)) as client:
        thread = await new_thread(client)
        refusal = await ask(client, thread, "பாரிஸ் வானிலை என்ன?")
        crisis = await ask(client, thread, "මට මැරෙන්න ඕන")
    assert refusal["answer"].startswith("மன்னிக்கவும்")
    assert crisis["answer"] == _SINHALA[CRISIS_MESSAGE]
