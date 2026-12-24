"""Health, readiness, and public configuration."""

from __future__ import annotations

from fastapi import FastAPI
from httpx import AsyncClient

from sahana_api.schemas.health import Check
from sahana_api.version import __version__

_SECRET_MARKERS = ("key", "secret", "token", "password", "url", "dsn", "database")


async def test_liveness(client: AsyncClient) -> None:
    response = await client.get("/health/live")
    assert (response.status_code, response.json()) == (200, {"status": "alive"})


async def test_readiness_names_what_is_missing(client: AsyncClient) -> None:
    response = await client.get("/health/ready")
    checks = {check["name"]: check for check in response.json()["checks"]}
    assert response.status_code == 503
    assert checks["postgres"]["detail"] == "missing config: database_url"
    assert checks["llm"]["ok"] is True
    assert checks["sign_in"]["ok"] is True


async def test_readiness_follows_registered_checks(app: FastAPI, client: AsyncClient) -> None:
    async def passing() -> Check:
        return Check(name="postgres", ok=True)

    async def failing() -> Check:
        return Check(name="qdrant", ok=False, detail="connection refused")

    app.state.readiness._checks[:] = [passing]
    assert (await client.get("/health/ready")).status_code == 200

    app.state.readiness.register(failing)
    response = await client.get("/health/ready")
    assert response.status_code == 503
    assert response.json()["checks"][1]["detail"] == "connection refused"


async def test_config_describes_the_deployment(client: AsyncClient) -> None:
    body = (await client.get("/config")).json()
    assert body["hospital_name"] == "Serendib General Hospital"
    assert body["version"] == __version__
    assert body["assistant_mode"] == "fake"


async def test_config_leaks_no_secrets_or_providers(client: AsyncClient) -> None:
    response = await client.get("/config")
    for key in response.json():
        assert not any(marker in key.lower() for marker in _SECRET_MARKERS), key
    for marker in ("qdrant", "groq", "openrouter", "openai", "tavily"):
        assert marker not in response.text.lower()


async def test_errors_use_the_envelope(client: AsyncClient) -> None:
    response = await client.get("/no-such-page")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "http_error"
