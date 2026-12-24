"""One command prepares empty stores, and running it again changes nothing."""

from __future__ import annotations

import pytest
from qdrant_client import AsyncQdrantClient
from sqlalchemy import func, select

from sahana_api.bootstrap import load_data
from sahana_api.config import Settings
from sahana_api.db import Database
from sahana_api.models.appointment import Appointment
from sahana_api.models.patient import Patient

pytestmark = [pytest.mark.pg, pytest.mark.qdrant]


async def test_bootstrap_is_repeatable(
    migrated_url: str, qdrant_url: str, qdrant_client: AsyncQdrantClient, collection_name: str
) -> None:
    settings = Settings(
        database_url=migrated_url,
        qdrant_url=qdrant_url,
        qdrant_kb_collection=collection_name,
        qdrant_cag_collection=f"{collection_name}_cache",
        kb_embedder="local",
        seed_demo_data=True,
    )
    counts = []
    for _ in range(2):
        await load_data(settings)
        db = Database.from_settings(settings)
        async with db.sessionmaker() as session:
            patients = await session.scalar(select(func.count()).select_from(Patient))
            appointments = await session.scalar(select(func.count()).select_from(Appointment))
        await db.dispose()
        counts.append(
            (patients or 0, appointments or 0, (await qdrant_client.count(collection_name)).count)
        )
    assert counts[0] == counts[1]
    assert min(counts[0]) > 0
