"""Sign-in: codes, sessions, guests, and the configuration that protects them."""

from __future__ import annotations

import datetime
import json
import uuid

import httpx
import pytest
from httpx import AsyncClient
from pydantic import ValidationError
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from sahana_api.auth.delivery import CodeDeliveryError, WebhookCodeSender, make_sign_in_check
from sahana_api.auth.tokens import SESSION_COOKIE, TokenSigner
from sahana_api.config import Settings
from sahana_api.models.sign_in_code import SignInCode
from tests.conftest import ChatClientFactory
from tests.support import ask, fake_models, new_phone, new_thread, sign_in

_SECRET = "s" * 40


# -- Tokens and configuration (no database) ---------------------------------
def _signer(secret: str = _SECRET, hours: float = 1) -> TokenSigner:
    return TokenSigner(secret=secret, lifetime=datetime.timedelta(hours=hours))


def test_token_round_trip() -> None:
    subject = uuid.uuid4()
    claims = _signer().verify(_signer().issue("patient", subject))
    assert claims is not None
    assert (claims.kind, claims.subject) == ("patient", subject)


def test_expired_forged_and_garbled_tokens_are_rejected() -> None:
    subject = uuid.uuid4()
    assert _signer().verify(_signer(hours=-1).issue("patient", subject)) is None
    assert _signer().verify(_signer(secret="x" * 40).issue("patient", subject)) is None
    assert _signer().verify("not-a-token") is None
    assert _signer().verify("") is None


def test_production_refuses_demo_codes_and_weak_secrets() -> None:
    with pytest.raises(ValidationError, match="AUTH_CODE_DELIVERY"):
        Settings(app_env="production", auth_secret=_SECRET, auth_code_delivery="demo")
    with pytest.raises(ValidationError, match="AUTH_SECRET") as failure:
        Settings(app_env="production", auth_secret="hunter2")
    assert "hunter2" not in str(failure.value)
    with pytest.raises(ValidationError, match="AUTH_SECRET"):
        Settings(app_env="production", auth_secret=None)
    assert Settings(app_env="production", auth_secret=_SECRET).app_env == "production"


async def test_sms_gateway_receives_the_code(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(202 if len(seen) == 1 else 500)

    real_client = httpx.AsyncClient
    monkeypatch.setattr(
        "sahana_api.auth.delivery.httpx.AsyncClient",
        lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs),
    )
    sender = WebhookCodeSender(url="https://sms.example/send", token="t0k", app_name="Sahana")

    assert await sender.send("+94771234567", "123456") is None
    assert seen[0].headers["authorization"] == "Bearer t0k"
    assert json.loads(seen[0].content)["to"] == "+94771234567"
    assert "123456" in json.loads(seen[0].content)["message"]
    with pytest.raises(CodeDeliveryError):
        await sender.send("+94771234567", "123456")


async def test_readiness_reports_missing_sms_gateway() -> None:
    check = await make_sign_in_check(Settings(auth_code_delivery="webhook"))()
    assert (check.ok, check.detail) == (False, "missing config: sms_webhook_url")


# -- The flow, against Postgres ---------------------------------------------
@pytest.mark.pg
async def test_sign_in_creates_then_recognises_a_patient(pg_client: AsyncClient) -> None:
    phone = new_phone()
    first = await sign_in(pg_client, phone, "Ada Lovelace")
    assert first["full_name"] == "Ada Lovelace"
    assert first["mrn"].startswith("P-")

    again = await sign_in(pg_client, phone)
    assert again["id"] == first["id"]
    assert again["full_name"] == "Ada Lovelace"


@pytest.mark.pg
async def test_the_session_endpoint_describes_the_caller(pg_client: AsyncClient) -> None:
    assert (await pg_client.get("/auth/session")).json() == {"kind": "none", "patient": None}
    await pg_client.post("/auth/guest")
    assert (await pg_client.get("/auth/session")).json()["kind"] == "guest"
    patient = await sign_in(pg_client, new_phone(), "Ada")
    assert (await pg_client.get("/auth/session")).json() == {"kind": "patient", "patient": patient}


@pytest.mark.pg
async def test_session_cookie_is_protected(pg_client: AsyncClient) -> None:
    phone = new_phone()
    code = (await pg_client.post("/auth/code", json={"phone": phone})).json()["demo_code"]
    response = await pg_client.post("/auth/verify", json={"phone": phone, "code": code})
    header = response.headers["set-cookie"].lower()
    assert header.startswith(SESSION_COOKIE)
    assert "httponly" in header
    assert "samesite=strict" in header


@pytest.mark.pg
async def test_wrong_code_is_rejected_and_a_code_works_once(pg_client: AsyncClient) -> None:
    phone = new_phone()
    code = (await pg_client.post("/auth/code", json={"phone": phone})).json()["demo_code"]
    wrong = f"{(int(code) + 1) % 1_000_000:06d}"

    refused = await pg_client.post("/auth/verify", json={"phone": phone, "code": wrong})
    assert refused.status_code == 400
    assert refused.json()["error"]["code"] == "invalid_code"
    assert (await pg_client.get("/patients/me")).status_code == 401

    body = {"phone": phone, "code": code}
    assert (await pg_client.post("/auth/verify", json=body)).status_code == 200
    assert (await pg_client.post("/auth/verify", json=body)).status_code == 400


@pytest.mark.pg
async def test_guessing_burns_the_code(pg_client: AsyncClient) -> None:
    phone = new_phone()
    code = (await pg_client.post("/auth/code", json={"phone": phone})).json()["demo_code"]
    for offset in range(1, 6):
        guess = f"{(int(code) + offset) % 1_000_000:06d}"
        await pg_client.post("/auth/verify", json={"phone": phone, "code": guess})
    # The right code no longer works once the attempts are used up.
    late = await pg_client.post("/auth/verify", json={"phone": phone, "code": code})
    assert late.status_code == 400


@pytest.mark.pg
async def test_expired_code_is_rejected(pg_client: AsyncClient, db_session: AsyncSession) -> None:
    phone = new_phone()
    code = (await pg_client.post("/auth/code", json={"phone": phone})).json()["demo_code"]
    past = datetime.datetime.now(datetime.UTC) - datetime.timedelta(seconds=1)
    await db_session.execute(
        update(SignInCode).where(SignInCode.phone == phone).values(expires_at=past)
    )
    response = await pg_client.post("/auth/verify", json={"phone": phone, "code": code})
    assert response.status_code == 400


@pytest.mark.pg
async def test_reply_does_not_reveal_whether_a_number_is_registered(
    pg_client: AsyncClient,
) -> None:
    known = new_phone()
    await sign_in(pg_client, known, "Known")
    replies = [
        await pg_client.post("/auth/code", json={"phone": phone}) for phone in (known, new_phone())
    ]
    assert replies[0].status_code == replies[1].status_code == 202
    assert replies[0].json().keys() == replies[1].json().keys()


@pytest.mark.pg
async def test_code_requests_are_limited_per_phone(migrated_url: str) -> None:
    from httpx import ASGITransport

    from sahana_api.main import create_app

    app = create_app(
        Settings(
            database_url=migrated_url,
            llm_mode="fake",
            tavily_mode="fake",
            auth_code_delivery="demo",
            rate_limit_code_per_phone="2/minute",
        )
    )
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as client,
    ):
        victim = new_phone()
        statuses = [
            (await client.post("/auth/code", json={"phone": victim})).status_code for _ in range(3)
        ]
        other = await client.post("/auth/code", json={"phone": new_phone()})
    assert statuses == [202, 202, 429]
    assert other.status_code == 202


@pytest.mark.pg
async def test_logout_ends_the_session(pg_client: AsyncClient) -> None:
    await sign_in(pg_client, new_phone())
    assert (await pg_client.get("/patients/me")).status_code == 200
    assert (await pg_client.post("/auth/logout")).status_code == 204
    assert (await pg_client.get("/patients/me")).status_code == 401


@pytest.mark.pg
async def test_a_guests_conversation_follows_them_into_their_account(
    build_chat_client: ChatClientFactory,
) -> None:
    async with build_chat_client(fake_models()) as client:
        thread = await new_thread(client)
        await ask(client, thread, "Hello")
        await sign_in(client, new_phone())
        listed = (await client.get("/sessions")).json()
        history = await client.get("/chat/history", params={"session_id": thread})
    assert [item["id"] for item in listed] == [thread]
    assert history.json()["total"] == 2
