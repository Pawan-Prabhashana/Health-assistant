"""Answer-cache behaviour against a real Qdrant with the local embedder."""

from __future__ import annotations

import datetime

import pytest
from qdrant_client import AsyncQdrantClient

from sahana_api.cag.cache import CagCache, CagCandidate, asks_the_same_thing
from sahana_api.embeddings.local import LocalEmbedder
from sahana_api.graph.decide import cache_gate

_QUESTION = "What are the visiting hours?"
_ANSWER = "General visiting hours are 11:00 to 13:00 and 16:00 to 19:00."
_THRESHOLD = 0.92


def _served(candidate: CagCandidate | None) -> bool:
    return (
        candidate is not None
        and cache_gate(
            candidate,
            None,
            threshold=_THRESHOLD,
            cacheable_routes=["rag"],
            policy="any_allowlisted",
        )[0]
    )


@pytest.fixture
def cache(
    qdrant_client: AsyncQdrantClient, collection_name: str, local_embedder: LocalEmbedder
) -> CagCache:
    return CagCache(
        qdrant_client,
        collection_name,
        local_embedder,
        similarity_threshold=_THRESHOLD,
        ttl_seconds=3600,
        cacheable_routes=["rag"],
    )


@pytest.mark.parametrize(
    ("first", "second", "same"),
    [
        ("What are the visiting hours?", "when are visiting hours", True),
        ("What are the visiting hours?", "What are the ICU visiting hours?", False),
        ("Cardiology clinic hours", "Dermatology clinic hours", False),
        ("Where is parking?", "Is parking free?", False),
    ],
)
def test_asks_the_same_thing(first: str, second: str, same: bool) -> None:
    assert asks_the_same_thing(first, second) is same


@pytest.mark.qdrant
async def test_repeat_and_reworded_questions_are_served(cache: CagCache) -> None:
    assert await cache.store(_QUESTION, _ANSWER, "rag", ["Visiting Hours"]) is True
    exact = await cache.peek(_QUESTION)
    assert _served(exact)
    assert exact is not None
    assert (exact.answer, exact.citations) == (_ANSWER, ("Visiting Hours",))
    assert _served(await cache.peek("what are your visiting hours"))


@pytest.mark.qdrant
@pytest.mark.parametrize(
    "question",
    [
        "What are the ICU visiting hours?",
        "What are the maternity visiting hours?",
        "What is the boiling point of water?",
    ],
)
async def test_similar_but_different_questions_are_not_served(
    cache: CagCache, question: str
) -> None:
    await cache.store(_QUESTION, _ANSWER, "rag")
    assert not _served(await cache.peek(question))


@pytest.mark.qdrant
@pytest.mark.parametrize(
    ("question", "route"),
    [
        ("Who is my doctor?", "crm"),
        ("Hello there, hospital", "direct"),
        ("My number is 077 123 4567, when can I visit?", "rag"),
        ("My name is Nimal, when are visiting hours?", "rag"),
        ("Is P-10023 allowed visitors?", "rag"),
        ("When is my next appointment?", "rag"),
        ("රෝගීන් බලන්න එන්න පුළුවන් කීයටද?", "rag"),
        ("எனது அடுத்த சந்திப்பு எப்போது?", "rag"),
    ],
)
async def test_personal_or_unlisted_answers_are_refused(
    cache: CagCache, question: str, route: str
) -> None:
    assert await cache.store(question, "answer", route) is False
    if route == "rag":
        assert await cache.peek(question) is None


@pytest.mark.qdrant
async def test_expired_entries_are_not_served(
    cache: CagCache, qdrant_client: AsyncQdrantClient, collection_name: str
) -> None:
    await cache.store(_QUESTION, _ANSWER, "rag")
    points, _ = await qdrant_client.scroll(collection_name, limit=1)
    past = (datetime.datetime.now(datetime.UTC) - datetime.timedelta(hours=1)).isoformat()
    await qdrant_client.set_payload(
        collection_name, payload={"expires_at": past}, points=[points[0].id]
    )
    assert not _served(await cache.peek(_QUESTION))
