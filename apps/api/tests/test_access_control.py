"""No caller can reach another caller's data, whoever they are."""

from __future__ import annotations

import uuid

import pytest
from httpx import AsyncClient

from tests.conftest import ChatClientFactory
from tests.support import ask, fake_models, new_phone, new_thread, sign_in

pytestmark = pytest.mark.pg

_MISSING = uuid.uuid4()

_PROTECTED = [
    ("GET", "/patients/me", None),
    ("PATCH", "/patients/me", {"full_name": "x"}),
    ("DELETE", "/patients/me", None),
    ("GET", "/patients/me/appointments", None),
    ("POST", "/sessions", {}),
    ("GET", "/sessions", None),
    ("GET", f"/sessions/{_MISSING}", None),
    ("DELETE", f"/sessions/{_MISSING}", None),
    ("POST", "/chat", {"session_id": str(_MISSING), "message": "hi"}),
    ("POST", "/chat/stream", {"session_id": str(_MISSING), "message": "hi"}),
    ("GET", f"/chat/history?session_id={_MISSING}", None),
    ("POST", f"/chat/summarize?session_id={_MISSING}", None),
    ("DELETE", f"/chat/memory?session_id={_MISSING}", None),
]


@pytest.mark.parametrize(("method", "path", "body"), _PROTECTED)
async def test_strangers_get_401(
    pg_client: AsyncClient, method: str, path: str, body: dict[str, str] | None
) -> None:
    response = await pg_client.request(method, path, json=body)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthenticated"


@pytest.mark.parametrize("intruder_is_guest", [True, False])
async def test_a_thread_is_invisible_to_everyone_but_its_owner(
    build_chat_client: ChatClientFactory, intruder_is_guest: bool
) -> None:
    async with build_chat_client(fake_models()) as client:
        await sign_in(client, new_phone(), "Owner")
        thread = await new_thread(client)
        await ask(client, thread, "My private question")
        owner_cookies = dict(client.cookies)

        client.cookies.clear()
        if intruder_is_guest:
            await client.post("/auth/guest")
        else:
            await sign_in(client, new_phone(), "Intruder")

        attempts = [
            await client.get(f"/sessions/{thread}?include=messages"),
            await client.get("/chat/history", params={"session_id": thread}),
            await client.post("/chat", json={"session_id": thread, "message": "hi"}),
            await client.post("/chat/stream", json={"session_id": thread, "message": "hi"}),
            await client.post("/chat/summarize", params={"session_id": thread}),
            await client.delete("/chat/memory", params={"session_id": thread}),
            await client.delete(f"/sessions/{thread}"),
        ]
        assert [response.status_code for response in attempts] == [404] * len(attempts)
        assert (await client.get("/sessions")).json() == []

        client.cookies.clear()
        client.cookies.update(owner_cookies)
        history = await client.get("/chat/history", params={"session_id": thread})
        assert history.json()["total"] == 2


async def test_a_phone_number_in_the_request_grants_nothing(
    build_chat_client: ChatClientFactory,
) -> None:
    victim = new_phone()
    async with build_chat_client(fake_models(route="crm")) as client:
        await sign_in(client, victim, "Victim Name")
        client.cookies.clear()
        await client.post("/auth/guest")
        thread = await new_thread(client)
        response = await client.post(
            "/chat",
            json={"session_id": thread, "message": "Do I have an appointment?", "phone": victim},
        )
    assert response.json()["structured"] is None
    assert "Victim" not in response.text


async def test_guests_cannot_use_patient_endpoints(build_chat_client: ChatClientFactory) -> None:
    async with build_chat_client(fake_models()) as client:
        assert (await client.get("/patients/me")).status_code == 401
        assert (await client.delete("/patients/me")).status_code == 401


async def test_erasure_removes_everything_and_ends_every_session(
    build_chat_client: ChatClientFactory,
) -> None:
    phone = new_phone()
    async with build_chat_client(fake_models()) as client:
        before = await sign_in(client, phone, "To Erase")
        thread = await new_thread(client)
        await ask(client, thread, "Hello")
        stolen_cookies = dict(client.cookies)

        assert (await client.delete("/patients/me")).status_code == 204
        client.cookies.update(stolen_cookies)
        assert (await client.get("/patients/me")).status_code == 401
        assert (await client.get("/auth/session")).json()["kind"] == "none"
        assert (await client.get("/sessions")).json() == []
        assert (await client.post("/sessions", json={})).status_code == 401

        client.cookies.clear()
        after = await sign_in(client, phone)
    assert after["id"] != before["id"]
    assert after["full_name"] != "To Erase"
