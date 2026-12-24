"""Correlation ids, metrics, input bounds, and rate limits."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator

import pytest
from httpx import AsyncClient
from pydantic import ValidationError
from starlette.requests import Request

from sahana_api.config import Settings
from sahana_api.metrics import record_turn
from sahana_api.ratelimit import RateLimiter, RateLimitExceededError, client_ip
from sahana_api.schemas.chat import ChatRequest


def _request(peer: str = "10.0.0.1", **headers: str) -> Request:
    raw = [(name.replace("_", "-").encode(), value.encode()) for name, value in headers.items()]
    scope = {"type": "http", "headers": raw, "client": (peer, 0), "method": "POST", "path": "/"}
    return Request(scope)


async def test_correlation_id_generated_and_returned(client: AsyncClient) -> None:
    response = await client.get("/health/live")
    assert response.status_code == 200
    assert response.headers.get("X-Request-ID")


async def test_correlation_id_echoed_when_supplied(client: AsyncClient) -> None:
    response = await client.get("/health/live", headers={"X-Request-ID": "trace-abc-123"})
    assert response.headers.get("X-Request-ID") == "trace-abc-123"


async def test_metrics_endpoint_exposes_recorded_series(client: AsyncClient) -> None:
    record_turn("rag", "proceed", 1700.0)
    response = await client.get("/metrics")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    body = response.text
    assert "sahana_chat_turns_total" in body
    assert "sahana_chat_turn_latency_seconds" in body
    assert "sahana_chat_cache_total" in body


async def test_body_size_limit_rejects_oversized_request(client: AsyncClient) -> None:
    # A body beyond the 65536-byte cap is rejected with 413 before routing or
    # body validation (the oversized payload never reaches the model path).
    huge = "x" * 70000
    response = await client.post("/chat", json={"session_id": str(uuid.uuid4()), "message": huge})
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "request_too_large"


def test_chat_request_rejects_overlong_message() -> None:
    with pytest.raises(ValidationError):
        ChatRequest(session_id=uuid.uuid4(), message="x" * 5000)


@pytest.mark.parametrize("value", ["a" * 200, "bad value", "new\tline", '{"x":1}'])
async def test_unsafe_correlation_ids_are_replaced(client: AsyncClient, value: str) -> None:
    response = await client.get("/health/live", headers={"X-Request-ID": value})
    assert response.headers["X-Request-ID"] != value


async def test_body_limit_counts_chunked_uploads(client: AsyncClient) -> None:
    async def chunks() -> AsyncIterator[bytes]:
        for _ in range(20):
            yield b"x" * 8192

    response = await client.post("/auth/code", content=chunks())
    assert response.status_code == 413


async def test_chat_limit_blocks_per_caller() -> None:
    limiter = RateLimiter(Settings(rate_limit_chat="2/minute"))
    for _ in range(2):
        await limiter.enforce_chat("patient:1")
    await limiter.enforce_chat("patient:2")
    with pytest.raises(RateLimitExceededError) as exc:
        await limiter.enforce_chat("patient:1")
    assert exc.value.retry_after >= 1


async def test_limits_can_be_disabled() -> None:
    limiter = RateLimiter(Settings(rate_limit_chat="1/minute", rate_limit_enabled=False))
    for _ in range(5):
        await limiter.enforce_chat("patient:1")


async def test_sign_in_is_limited_per_address_across_phones() -> None:
    limiter = RateLimiter(Settings(rate_limit_auth_per_ip="2/minute"))
    await limiter.enforce_code_request(_request(), "+94771234567")
    await limiter.enforce_code_request(_request(), "+94771234568")
    with pytest.raises(RateLimitExceededError):
        await limiter.enforce_code_request(_request(), "+94771234569")


def test_client_address_cannot_be_spoofed() -> None:
    forged = _request(x_real_ip="6.6.6.6", x_forwarded_for="7.7.7.7")
    assert client_ip(forged, trust_proxy=False) == "10.0.0.1"
    assert client_ip(forged, trust_proxy=True) == "6.6.6.6"
    only_forwarded = _request(x_forwarded_for="7.7.7.7")
    assert client_ip(only_forwarded, trust_proxy=True) == "10.0.0.1"
