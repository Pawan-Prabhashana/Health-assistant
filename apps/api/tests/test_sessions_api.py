"""Conversation threads."""

from __future__ import annotations

import pytest
from httpx import AsyncClient

from tests.conftest import ChatClientFactory
from tests.support import ask, fake_models, new_phone, new_thread, sign_in

pytestmark = pytest.mark.pg


async def test_a_thread_is_named_after_its_first_message(
    build_chat_client: ChatClientFactory,
) -> None:
    question = "What documents do I need to bring when I register as a new patient next week?"
    async with build_chat_client(fake_models()) as client:
        thread = await new_thread(client)
        await ask(client, thread, question)
        await ask(client, thread, "And parking?")
        title = (await client.get(f"/sessions/{thread}")).json()["title"]
    assert title.endswith("…")
    assert question.startswith(title[:-1])
    assert len(title) <= 61


async def test_words_said_in_an_emergency_do_not_become_the_title(
    build_chat_client: ChatClientFactory,
) -> None:
    async with build_chat_client(fake_models()) as client:
        thread = await new_thread(client)
        await ask(client, thread, "I want to die")
        assert (await client.get(f"/sessions/{thread}")).json()["title"] == "New conversation"
        await ask(client, thread, "What are the visiting hours?")
        title = (await client.get(f"/sessions/{thread}")).json()["title"]
    assert title == "What are the visiting hours?"


async def test_threads_are_listed_most_recently_used_first(
    build_chat_client: ChatClientFactory,
) -> None:
    async with build_chat_client(fake_models()) as client:
        older, newer = await new_thread(client), await new_thread(client)
        await ask(client, older, "Hello again")
        listed = [item["id"] for item in (await client.get("/sessions")).json()]
    assert listed == [older, newer]


async def test_list_bounds(pg_client: AsyncClient) -> None:
    await sign_in(pg_client, new_phone())
    for _ in range(3):
        await new_thread(pg_client)
    assert len((await pg_client.get("/sessions", params={"limit": 2})).json()) == 2
    assert (await pg_client.get("/sessions", params={"limit": 101})).status_code == 422


async def test_messages_are_embedded_only_on_request(
    build_chat_client: ChatClientFactory,
) -> None:
    async with build_chat_client(fake_models()) as client:
        thread = await new_thread(client)
        await ask(client, thread, "Hello")
        plain = (await client.get(f"/sessions/{thread}")).json()
        full = (await client.get(f"/sessions/{thread}", params={"include": "messages"})).json()
    assert plain["messages"] is None
    assert [item["role"] for item in full["messages"]] == ["user", "assistant"]


async def test_delete(pg_client: AsyncClient) -> None:
    await sign_in(pg_client, new_phone())
    thread = await new_thread(pg_client)
    assert (await pg_client.delete(f"/sessions/{thread}")).status_code == 204
    assert (await pg_client.get(f"/sessions/{thread}")).status_code == 404


async def test_thread_cap(build_chat_client: ChatClientFactory) -> None:
    async with build_chat_client(fake_models(), max_sessions_per_patient=1) as client:
        await new_thread(client)
        second = await client.post("/sessions", json={})
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "session_limit_reached"
