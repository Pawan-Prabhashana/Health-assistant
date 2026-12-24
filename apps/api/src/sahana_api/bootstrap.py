"""Prepare the data stores before the API starts.

Run with ``python -m sahana_api.bootstrap``. The compose ``setup`` service runs it
on every ``docker compose up``: it applies migrations, seeds the demo patients when
asked to, and loads the knowledge base. Each step is safe to repeat, and a store
that is not configured is skipped.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

from alembic import command
from alembic.config import Config

from sahana_api.config import Settings, get_settings
from sahana_api.kb.ingest import resolve_kb_root, run_ingest
from sahana_api.logging import configure_logging, get_logger
from sahana_api.seed import seed

_logger = get_logger("sahana_api.bootstrap")


def _alembic_ini() -> Path:
    for parent in Path(__file__).resolve().parents:
        candidate = parent / "alembic.ini"
        if candidate.is_file():
            return candidate
    raise SystemExit("alembic.ini not found")


def migrate() -> None:
    """Upgrade the database to the latest schema."""
    ini = _alembic_ini()
    config = Config(str(ini))
    config.set_main_option("script_location", str(ini.parent / "alembic"))
    command.upgrade(config, "head")


async def load_data(settings: Settings) -> None:
    """Seed the demo patients when asked to, and load the knowledge base."""
    if settings.database_url is not None and settings.seed_demo_data:
        await seed(settings)
    if settings.qdrant_url is not None:
        await run_ingest(settings, root=resolve_kb_root(None))
    else:
        _logger.warning("bootstrap.skipped", step="knowledge_base", reason="no qdrant_url")


def main() -> None:
    settings = get_settings()
    configure_logging(settings)
    if settings.database_url is not None:
        migrate()
        # Alembic installs its own logging, so put ours back.
        configure_logging(settings)
    else:
        _logger.warning("bootstrap.skipped", step="migrations", reason="no database_url")
    asyncio.run(load_data(settings))
    _logger.info("bootstrap.completed")


if __name__ == "__main__":
    main()
