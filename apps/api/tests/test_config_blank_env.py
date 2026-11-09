"""Regression: a blank env value (e.g. ``SAHANA_DATABASE_URL=``) must behave as
unset, not as the empty string. A present-but-blank line loads as ``""`` (which is
not ``None``), and before the fix that empty string was handed to the SQLAlchemy
engine builder and crashed the app at startup (``ArgumentError``), so the api
never became healthy and ``web`` never served. The config layer now coerces
blank/whitespace-only optional values to ``None`` so the app boots and reports the
dependency as not configured instead of crashing. Fast tier: no Docker, no keys."""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from sahana_api.config import Settings
from sahana_api.main import create_app


def test_blank_optional_env_values_coerce_to_none(monkeypatch: pytest.MonkeyPatch) -> None:
    # A present-but-blank env line, and a whitespace-only one, both read as unset;
    # a real value is preserved untouched.
    monkeypatch.setenv("SAHANA_DATABASE_URL", "")
    monkeypatch.setenv("SAHANA_DATABASE_MIGRATION_URL", "   ")
    monkeypatch.setenv("SAHANA_QDRANT_URL", "")
    monkeypatch.setenv("SAHANA_GROQ_API_KEY", "")
    monkeypatch.setenv("SAHANA_OPENAI_API_KEY", "")
    monkeypatch.setenv("SAHANA_TAVILY_API_KEY", "real-tavily-key")

    settings = Settings(_env_file=None)  # type: ignore[call-arg]  # pydantic-settings init kwarg

    assert settings.database_url is None
    assert settings.database_migration_url is None
    assert settings.qdrant_url is None
    assert settings.groq_api_key is None
    assert settings.openai_api_key is None
    assert settings.tavily_api_key == "real-tavily-key"


async def test_app_boots_with_blank_database_url() -> None:
    # Blank database/qdrant URLs must not crash the lifespan. Before the fix this
    # raised ArgumentError building the engine from "".
    app = create_app(
        Settings(
            database_url="",
            database_migration_url="",
            qdrant_url="",
            llm_mode="fake",
            tavily_mode="fake",
            rate_limit_enabled=False,
        )
    )
    transport = ASGITransport(app=app)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=transport, base_url="http://testserver") as client,
    ):
        live = await client.get("/health/live")
        assert live.status_code == 200
        assert live.json() == {"status": "alive"}

        ready = await client.get("/health/ready")
        assert ready.status_code == 200
        body = ready.json()
        # Postgres is unconfigured, so it is reported as not-ready rather than
        # checked-and-failing: no postgres check is registered (matching the
        # established unset-DB contract), and nothing crashed getting here.
        assert all(check["name"] != "postgres" for check in body["checks"])
