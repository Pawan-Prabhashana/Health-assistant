"""Regression: a CAG cache lookup must never break the chat turn that fans out to
it. The cache is an accelerator, if the embedder cold-starts or Qdrant is
unreachable, ``peek`` degrades to a miss (``None``) instead of raising. Before the
fix, an unguarded ``peek`` propagated the error out of the fan-out and the turn
failed with ``pipeline_error`` before it even routed. Fast tier: no containers."""

from __future__ import annotations

from typing import Any, cast

from sahana_api.cag.cache import CagCache
from sahana_api.embeddings.base import Embedder


class _BoomClient:
    """A Qdrant client stand-in whose first call fails, as if it were unreachable."""

    async def collection_exists(self, _name: str) -> bool:
        raise ConnectionError("qdrant unreachable")


class _BoomEmbedder:
    model_name = "boom"

    async def embed(self, _texts: list[str]) -> list[list[float]]:
        raise RuntimeError("embedder failed to load")


def _cache(*, client: object, embedder: Embedder) -> CagCache:
    return CagCache(
        cast(Any, client),
        "sahana_cag",
        embedder,
        similarity_threshold=0.9,
        ttl_seconds=60,
        cacheable_routes=["rag"],
    )


async def test_peek_returns_none_when_qdrant_is_unreachable() -> None:
    cache = _cache(client=_BoomClient(), embedder=cast(Embedder, _BoomEmbedder()))
    assert await cache.peek("what are your visiting hours?") is None


async def test_peek_returns_none_when_the_embedder_fails() -> None:
    # Collection check passes; the embedder raises, still a clean miss, no crash.
    class _OkClient:
        async def collection_exists(self, _name: str) -> bool:
            return True

    cache = _cache(client=_OkClient(), embedder=cast(Embedder, _BoomEmbedder()))
    assert await cache.peek("hello there") is None
