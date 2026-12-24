"""Collection provisioning."""

from __future__ import annotations

from qdrant_client import AsyncQdrantClient
from qdrant_client.models import Distance, Filter, FilterSelector, VectorParams

from sahana_api.logging import get_logger

_logger = get_logger("sahana_api.vector.collections")


async def _has_dimension(client: AsyncQdrantClient, name: str, dimension: int) -> bool:
    vectors = (await client.get_collection(name)).config.params.vectors
    return isinstance(vectors, VectorParams) and vectors.size == dimension


async def ensure_collection(
    client: AsyncQdrantClient,
    name: str,
    *,
    dimension: int,
    recreate: bool = False,
) -> bool:
    """Ensure a cosine collection ``name`` of ``dimension`` exists.

    A collection built for another embedder is rebuilt, since its vectors are
    unusable. Returns ``True`` when the collection was created.
    """
    if await client.collection_exists(name):
        if not recreate and await _has_dimension(client, name, dimension):
            return False
        await client.delete_collection(name)
        _logger.info("collection.dropped", collection=name)

    await client.create_collection(
        collection_name=name,
        vectors_config=VectorParams(size=dimension, distance=Distance.COSINE),
    )
    _logger.info("collection.created", collection=name, dimension=dimension)
    return True


async def empty_collection(client: AsyncQdrantClient, name: str) -> None:
    """Delete every point of ``name``, if it exists."""
    if await client.collection_exists(name):
        await client.delete(collection_name=name, points_selector=FilterSelector(filter=Filter()))
        _logger.info("collection.emptied", collection=name)
