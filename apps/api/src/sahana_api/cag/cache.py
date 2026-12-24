"""Nearest-neighbour cache of knowledge-base answers (CAG).

A question is embedded with the local model and compared with the closest question
already answered. The stored answer is served only when it is similar enough, asks
about the same specifics, has not expired, and came from an allowlisted route.

The cache is shared by every caller, so it may hold only answers that are right for
anyone. ``store`` therefore refuses non-allowlisted routes and any question that
contains something personal. See ADR 0008.
"""

from __future__ import annotations

import datetime
import re
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from qdrant_client import AsyncQdrantClient
from qdrant_client.models import PointStruct

from sahana_api.embeddings.base import Embedder
from sahana_api.logging import get_logger
from sahana_api.text import content_words, language_of
from sahana_api.vector.collections import ensure_collection

_logger = get_logger("sahana_api.cag")

_POINT_NAMESPACE = uuid.uuid5(uuid.NAMESPACE_DNS, "cag.sahana.local")

_QUESTION = "question"
_ANSWER = "answer"
_ROUTE = "route"
_CITATIONS = "citations"
_CREATED_AT = "created_at"
_EXPIRES_AT = "expires_at"
_HIT_COUNT = "hit_count"

# Phone and identity numbers, record numbers, email addresses, self-introductions.
_PERSONAL = re.compile(
    r"\d[\d\s-]{6,}\d|\bP-\d{3,}\b|\S+@\S+\.\S+|\bmy name is\b|\bi am called\b"
    r"|\bmy (?:\w+ ){0,2}(?:appointments?|bookings?|records?|results?|status|bill)\b",
    re.IGNORECASE,
)


def is_shareable(question: str) -> bool:
    """Whether one caller's answer to ``question`` could suit another.

    The local embedding model reads English only. It scores unrelated Sinhala or
    Tamil sentences as identical, so those questions never use the cache.
    """
    return (
        language_of(question) == "en"
        and not _PERSONAL.search(question)
        and bool(content_words(question))
    )


@dataclass(frozen=True)
class CagCandidate:
    """The nearest cached entry, before the decision graph gates it."""

    answer: str
    route: str
    score: float
    expired: bool
    citations: tuple[str, ...] = ()
    same_specifics: bool = True


def _now() -> datetime.datetime:
    return datetime.datetime.now(datetime.UTC)


def _point_id(question: str) -> str:
    """Deterministic id per normalized question, so repeats overwrite in place."""
    return str(uuid.uuid5(_POINT_NAMESPACE, question.strip().lower()))


def asks_the_same_thing(question: str, cached_question: str) -> bool:
    """Whether two questions name the same things.

    Sentence embeddings place "ICU visiting hours" very close to "visiting hours",
    yet the answers differ. Requiring the same content words keeps the speed of
    vector search without that mistake.
    """
    return content_words(question) == content_words(cached_question)


class CagCache:
    """Nearest-neighbour answer cache over one Qdrant collection."""

    def __init__(
        self,
        client: AsyncQdrantClient,
        collection: str,
        embedder: Embedder,
        *,
        similarity_threshold: float,
        ttl_seconds: int,
        cacheable_routes: list[str],
    ) -> None:
        self._client = client
        self._collection = collection
        self._embedder = embedder
        self._threshold = similarity_threshold
        self._ttl_seconds = ttl_seconds
        self._cacheable_routes = frozenset(cacheable_routes)
        self._provisioned = False

    async def _ensure_collection(self) -> None:
        if not self._provisioned:
            await ensure_collection(
                self._client, self._collection, dimension=self._embedder.dimension
            )
            self._provisioned = True

    async def warm_up(self) -> None:
        """Load the embedding model so the first question does not pay for it."""
        try:
            await self._embedder.embed(["warm up"])
        except Exception as exc:  # the cache is optional, so startup must not fail
            _logger.warning("cag.warm_up.failed", error=type(exc).__name__)

    async def store(
        self, question: str, answer: str, route: str, citations: Sequence[str] = ()
    ) -> bool:
        """Cache an answer. Returns ``False`` and stores nothing when it is not allowed."""
        if route not in self._cacheable_routes:
            _logger.info("cag.store.rejected", reason="route", route=route)
            return False
        if not is_shareable(question):
            _logger.info("cag.store.rejected", reason="not_shareable")
            return False

        await self._ensure_collection()
        vector = (await self._embedder.embed([question]))[0]
        created = _now()
        expires = (
            created + datetime.timedelta(seconds=self._ttl_seconds)
            if self._ttl_seconds > 0
            else None
        )
        payload: dict[str, Any] = {
            _QUESTION: question,
            _ANSWER: answer,
            _ROUTE: route,
            _CITATIONS: list(citations),
            _CREATED_AT: created.isoformat(),
            _EXPIRES_AT: expires.isoformat() if expires is not None else None,
            _HIT_COUNT: 0,
        }
        await self._client.upsert(
            collection_name=self._collection,
            points=[PointStruct(id=_point_id(question), vector=vector, payload=payload)],
        )
        return True

    async def record_hit(self, question: str) -> None:
        """Increment the hit count of the entry served for ``question`` (best effort)."""
        try:
            await self._ensure_collection()
            vector = (await self._embedder.embed([question]))[0]
            response = await self._client.query_points(
                collection_name=self._collection, query=vector, limit=1, with_payload=True
            )
            if not response.points or response.points[0].score < self._threshold:
                return
            top = response.points[0]
            hit_count = int((top.payload or {}).get(_HIT_COUNT, 0)) + 1
            await self._client.set_payload(
                collection_name=self._collection, payload={_HIT_COUNT: hit_count}, points=[top.id]
            )
        except Exception as exc:  # accounting must never break a response
            _logger.warning("cag.record_hit.failed", error=type(exc).__name__)

    async def peek(self, question: str) -> CagCandidate | None:
        """Return the nearest cached entry without gating or changing anything.

        The cache only makes answers faster, so any failure here is a miss.
        """
        if not is_shareable(question):
            return None
        try:
            await self._ensure_collection()
            vector = (await self._embedder.embed([question]))[0]
            response = await self._client.query_points(
                collection_name=self._collection, query=vector, limit=1, with_payload=True
            )
        except Exception as exc:  # a cache failure must never break the turn
            _logger.warning("cag.peek.failed", error=type(exc).__name__)
            return None
        if not response.points:
            return None

        top = response.points[0]
        payload = top.payload or {}
        expires_at = (
            datetime.datetime.fromisoformat(payload[_EXPIRES_AT])
            if payload.get(_EXPIRES_AT) is not None
            else None
        )
        return CagCandidate(
            answer=str(payload[_ANSWER]),
            route=str(payload[_ROUTE]),
            score=top.score,
            expired=expires_at is not None and _now() > expires_at,
            citations=tuple(payload.get(_CITATIONS, ())),
            same_specifics=asks_the_same_thing(question, str(payload[_QUESTION])),
        )
