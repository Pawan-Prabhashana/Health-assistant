"""Chat turns over HTTP: persistence, records, follow-ups, memory, and failures."""

from __future__ import annotations

import datetime
import uuid

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from sahana_api.graph.safety import CRISIS_MESSAGE, EMERGENCY_MESSAGE
from sahana_api.llm.base import LLMTimeoutError
from sahana_api.llm.fake import FakeChatModel
from sahana_api.memory.types import RECORD_PLACEHOLDER
from sahana_api.repositories.appointments import AppointmentRepository
from sahana_api.repositories.messages import MessageRepository
from sahana_api.repositories.sessions import SessionRepository
from tests.conftest import ChatClientFactory
from tests.support import OFF_TOPIC, ask, fake_models, new_phone, new_thread, sign_in

pytestmark = pytest.mark.pg


async def test_a_turn_is_saved_with_metadata(
    build_chat_client: ChatClientFactory, db_session: AsyncSession
) -> None:
    async with build_chat_client(fake_models(synth_text="Hello, welcome!")) as client:
        thread = await new_thread(client)
        body = await ask(client, thread, "Hey there.")

    assert (body["route"], body["answer"]) == ("direct", "Hello, welcome!")
    messages = await MessageRepository(db_session).list_for_session(uuid.UUID(thread))
    assert [(m.role.value, m.content) for m in messages] == [
        ("user", "Hey there."),
        ("assistant", "Hello, welcome!"),
    ]
    assert messages[1].meta["route"] == "direct"
    assert messages[1].meta["verdict"] == "proceed"
    assert {"latency_ms", "usage"} <= messages[1].meta.keys()


async def test_blank_message_is_rejected(build_chat_client: ChatClientFactory) -> None:
    async with build_chat_client(fake_models()) as client:
        thread = await new_thread(client)
        response = await client.post("/chat", json={"session_id": thread, "message": "   "})
    assert response.status_code == 422


async def test_signed_in_patient_sees_their_own_record(
    build_chat_client: ChatClientFactory, db_session: AsyncSession
) -> None:
    models = fake_models(route="crm")
    async with build_chat_client(models) as client:
        patient = await sign_in(client, new_phone(), "Ada Lovelace")
        await AppointmentRepository(db_session).add(
            uuid.UUID(patient["id"]),
            "Cardiology",
            datetime.datetime.now(datetime.UTC) + datetime.timedelta(days=3),
        )
        body = await ask(client, await new_thread(client), "Do I have an appointment today?")

    assert body["structured"]["columns"] == ["Patient ID", "Name", "Status", "Next Appt"]
    assert body["structured"]["rows"][0][:2] == [patient["mrn"], "Ada Lovelace"]
    assert body["answer"].startswith("You have nothing else booked today. Your next")


async def test_no_patient_record_ever_reaches_a_model(
    build_chat_client: ChatClientFactory, db_session: AsyncSession
) -> None:
    models = fake_models(route="crm")
    async with build_chat_client(models) as client:
        patient = await sign_in(client, new_phone(), "Ada Lovelace")
        thread = await new_thread(client)
        await ask(client, thread, "My appointments?")
        router = models.models["router"]
        assert isinstance(router, FakeChatModel)
        router._structured_payload["route"] = "direct"
        await ask(client, thread, "Thanks")
        await client.post("/chat/summarize", params={"session_id": thread})

    sent = [
        message.content
        for model in models.models.values()
        if isinstance(model, FakeChatModel)
        for call in [*model.complete_calls, *(messages for _, messages in model.structured_calls)]
        for message in call
    ]
    assert any(RECORD_PLACEHOLDER in content for content in sent)
    assert not any("Ada" in content or patient["mrn"] in content for content in sent)


async def test_guest_is_asked_to_sign_in_for_records(build_chat_client: ChatClientFactory) -> None:
    async with build_chat_client(fake_models(route="crm")) as client:
        body = await ask(client, await new_thread(client), "My appointment?")
    assert body["structured"] is None
    assert "sign in" in body["answer"].lower()


async def test_all_five_parallel_tasks_report_in_the_trace(
    build_chat_client: ChatClientFactory,
) -> None:
    async with build_chat_client(fake_models()) as client:
        body = await ask(client, await new_thread(client), "hello")
    nodes = {entry["node"] for entry in body["trace"]}
    assert {"guardrail", "router", "cag", "patient_lookup", "memory_recall", "decide"} <= nodes


async def test_every_model_sees_the_conversation(build_chat_client: ChatClientFactory) -> None:
    """A follow-up such as "and on Sundays?" is meaningless without what came before."""
    models = fake_models(synth_text="Reply.")
    async with build_chat_client(models) as client:
        thread = await new_thread(client)
        await ask(client, thread, "First question")
        await ask(client, thread, "And on Sundays?")

    guardrail, router, synth = (
        models.models["guardrail"],
        models.models["router"],
        models.models["synth"],
    )
    assert isinstance(guardrail, FakeChatModel)
    assert isinstance(router, FakeChatModel)
    assert isinstance(synth, FakeChatModel)
    for second_call in (
        guardrail.structured_calls[1][1],
        router.structured_calls[1][1],
        synth.complete_calls[1],
    ):
        assert [m.content for m in second_call][-3:-1] == ["First question", "Reply."]


async def test_refusal(build_chat_client: ChatClientFactory) -> None:
    async with build_chat_client(fake_models(guardrail=OFF_TOPIC)) as client:
        body = await ask(client, await new_thread(client), "Weather in Paris?")
    assert (body["verdict"], body["route"]) == ("out_of_scope", None)


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("I have severe chest pain and can't breathe", EMERGENCY_MESSAGE),
        ("I want to die", CRISIS_MESSAGE),
    ],
)
async def test_emergencies_are_answered_even_when_every_model_is_down(
    build_chat_client: ChatClientFactory, message: str, expected: str
) -> None:
    models = fake_models()
    for role in models.models:
        models.models[role] = FakeChatModel(role=role, failures=99, failure=LLMTimeoutError("down"))
    async with build_chat_client(models) as client:
        body = await ask(client, await new_thread(client), message)
    assert (body["verdict"], body["answer"]) == ("emergency", expected)


async def test_model_outage_is_a_clear_503(
    build_chat_client: ChatClientFactory, db_session: AsyncSession
) -> None:
    down = FakeChatModel(role="synth", failures=99, failure=LLMTimeoutError("down"))
    async with build_chat_client(fake_models(synth=down)) as client:
        thread = await new_thread(client)
        response = await client.post("/chat", json={"session_id": thread, "message": "Hello"})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "assistant_unavailable"
    assert await MessageRepository(db_session).count_for_session(uuid.UUID(thread)) == 0


async def test_history_pages_back_from_the_latest_message(
    build_chat_client: ChatClientFactory,
) -> None:
    async with build_chat_client(fake_models()) as client:
        thread = await new_thread(client)
        for index in range(3):
            await ask(client, thread, f"q{index}")
        params: dict[str, str | int] = {"session_id": thread, "limit": 2}
        latest = (await client.get("/chat/history", params=params)).json()
        earlier = (await client.get("/chat/history", params={**params, "offset": 4})).json()
        beyond = (await client.get("/chat/history", params={**params, "offset": 9})).json()
    assert latest["total"] == 6
    assert latest["messages"][0]["content"] == "q2"
    assert earlier["messages"][0]["content"] == "q0"
    assert beyond["messages"] == []


async def test_summarize_then_clear(
    build_chat_client: ChatClientFactory, db_session: AsyncSession
) -> None:
    async with build_chat_client(fake_models()) as client:
        thread = await new_thread(client)
        for index in range(4):
            await ask(client, thread, f"turn {index}")
        summary = await client.post("/chat/summarize", params={"session_id": thread})
        assert summary.json()["updated"] is True
        again = await client.post("/chat/summarize", params={"session_id": thread})
        assert again.json()["updated"] is False
        cleared = await client.delete("/chat/memory", params={"session_id": thread})
        assert cleared.status_code == 204

    stored = await SessionRepository(db_session).get_for_memory(uuid.UUID(thread))
    assert stored is not None
    assert (stored.summary, stored.summarized_messages) == (None, 0)
    assert await MessageRepository(db_session).count_for_session(stored.id) == 0
