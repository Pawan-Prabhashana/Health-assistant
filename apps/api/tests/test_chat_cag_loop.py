"""The closed CAG loop: cacheable answers are stored, identical FAQs hit cache."""

from __future__ import annotations

from typing import Any

import pytest
from qdrant_client import AsyncQdrantClient

from sahana_api.cag.cache import CagCache
from sahana_api.embeddings.local import LocalEmbedder
from sahana_api.kb.retriever import ScoredChunk
from tests.conftest import ChatClientFactory
from tests.support import ask, fake_models, new_thread

pytestmark = [pytest.mark.pg, pytest.mark.qdrant]

_CHUNK = ScoredChunk(
    score=0.9,
    doc_id="skin",
    title="Skin Inspection Procedure",
    source="procedures/skin-inspection",
    section="Steps",
    chunk_index=0,
    text="Obtain consent, then inspect the skin systematically.",
)


class _FakeRetriever:
    async def search(self, query: str, top_k: int) -> list[ScoredChunk]:
        return [_CHUNK][:top_k]


def _cache(client: AsyncQdrantClient, collection: str, embedder: LocalEmbedder) -> CagCache:
    return CagCache(
        client,
        collection,
        embedder,
        similarity_threshold=0.9,
        ttl_seconds=3600,
        cacheable_routes=["rag"],
    )


async def _point_payloads(client: AsyncQdrantClient, collection: str) -> list[dict[str, Any]]:
    points, _ = await client.scroll(collection, limit=100, with_payload=True)
    return [point.payload or {} for point in points]


async def test_miss_then_store_then_hit_for_another_caller(
    build_chat_client: ChatClientFactory,
    qdrant_client: AsyncQdrantClient,
    collection_name: str,
    local_embedder: LocalEmbedder,
) -> None:
    cag = _cache(qdrant_client, collection_name, local_embedder)
    question = "What is the procedure for a skin inspection?"
    models = fake_models(route="rag", synth_text="Inspect the skin systematically.")
    async with build_chat_client(models, cag=cag, retriever=_FakeRetriever()) as client:
        first = await ask(client, await new_thread(client), question)
        await client.post("/auth/guest")
        second = await ask(client, await new_thread(client), question)

    assert first["verdict"] == "proceed"
    assert second["verdict"] == "cache_hit"
    assert second["answer"] == first["answer"]
    assert second["citations"] == first["citations"] != []

    payloads = await _point_payloads(qdrant_client, collection_name)
    assert [(item["route"], item["hit_count"]) for item in payloads] == [("rag", 1)]


@pytest.mark.parametrize("route", ["crm", "direct", "web_search"])
async def test_only_handbook_answers_are_cached(
    build_chat_client: ChatClientFactory,
    qdrant_client: AsyncQdrantClient,
    collection_name: str,
    local_embedder: LocalEmbedder,
    route: str,
) -> None:
    cag = _cache(qdrant_client, collection_name, local_embedder)
    async with build_chat_client(fake_models(route=route), cag=cag) as client:
        await ask(client, await new_thread(client), "Tell me about the cardiology clinic")
    assert await _point_payloads(qdrant_client, collection_name) == []


async def test_a_follow_up_is_not_cached(
    build_chat_client: ChatClientFactory,
    qdrant_client: AsyncQdrantClient,
    collection_name: str,
    local_embedder: LocalEmbedder,
) -> None:
    """The answer to "how long does it take?" belongs to one conversation only."""
    cag = _cache(qdrant_client, collection_name, local_embedder)
    models = fake_models(route="rag")
    async with build_chat_client(models, cag=cag, retriever=_FakeRetriever()) as client:
        thread = await new_thread(client)
        await ask(client, thread, "What is the skin inspection procedure?")
        await ask(client, thread, "How long does the result take?")
    questions = [item["question"] for item in await _point_payloads(qdrant_client, collection_name)]
    assert questions == ["What is the skin inspection procedure?"]
