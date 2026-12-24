"""Delivery of one-time sign-in codes."""

from __future__ import annotations

from typing import Protocol

import httpx

from sahana_api.config import Settings
from sahana_api.logging import get_logger
from sahana_api.readiness import DependencyCheck
from sahana_api.schemas.health import Check

_logger = get_logger("sahana_api.auth.delivery")

_TIMEOUT_SECONDS = 10.0


class CodeDeliveryError(RuntimeError):
    """Raised when a code could not be handed to the SMS gateway."""


class CodeSender(Protocol):
    """Sends a code. Returns it only when the caller may be shown it (demo mode)."""

    async def send(self, phone: str, code: str) -> str | None: ...


class DemoCodeSender:
    """Hands the code back so the app can be tried without an SMS gateway."""

    async def send(self, phone: str, code: str) -> str | None:
        return code


class WebhookCodeSender:
    """Posts ``{"to", "message"}`` to an SMS gateway or a small adapter for one."""

    def __init__(self, *, url: str | None, token: str | None, app_name: str) -> None:
        self._url = url
        self._token = token
        self._app_name = app_name

    async def send(self, phone: str, code: str) -> str | None:
        if self._url is None:
            raise CodeDeliveryError("SAHANA_SMS_WEBHOOK_URL is not configured")
        headers = {"Authorization": f"Bearer {self._token}"} if self._token else {}
        message = f"{code} is your {self._app_name} sign-in code. Never share it with anyone."
        try:
            async with httpx.AsyncClient(timeout=_TIMEOUT_SECONDS) as client:
                response = await client.post(
                    self._url, json={"to": phone, "message": message}, headers=headers
                )
                response.raise_for_status()
        except httpx.HTTPError as exc:
            _logger.warning("auth.code.delivery_failed", error=type(exc).__name__)
            raise CodeDeliveryError("the SMS gateway did not accept the message") from exc
        return None


def build_code_sender(settings: Settings) -> CodeSender:
    if settings.auth_code_delivery == "demo":
        return DemoCodeSender()
    return WebhookCodeSender(
        url=settings.sms_webhook_url,
        token=settings.sms_webhook_token,
        app_name=settings.app_name,
    )


def make_sign_in_check(settings: Settings) -> DependencyCheck:
    """Config-only readiness: can this deployment deliver a sign-in code?"""

    async def check() -> Check:
        if settings.auth_code_delivery == "demo":
            return Check(name="sign_in", ok=True, detail="demo codes shown on screen")
        if settings.sms_webhook_url is None:
            return Check(name="sign_in", ok=False, detail="missing config: sms_webhook_url")
        return Check(name="sign_in", ok=True, detail=None)

    return check
