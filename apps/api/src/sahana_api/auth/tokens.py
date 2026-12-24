"""Signed session tokens.

The browser holds a short-lived HS256 token in an HttpOnly cookie. It names the
caller (a patient or a guest) by opaque id and carries nothing personal.
"""

from __future__ import annotations

import datetime
import secrets
import uuid
from dataclasses import dataclass
from typing import Literal

import jwt

from sahana_api.config import Settings
from sahana_api.logging import get_logger

SESSION_COOKIE = "sahana_session"

_ALGORITHM = "HS256"
_AUDIENCE = "sahana-web"

PrincipalKind = Literal["patient", "guest"]

_logger = get_logger("sahana_api.auth")


@dataclass(frozen=True)
class SessionClaims:
    """The verified contents of a session token."""

    kind: PrincipalKind
    subject: uuid.UUID


class TokenSigner:
    """Issues and verifies session tokens."""

    def __init__(self, *, secret: str, lifetime: datetime.timedelta) -> None:
        self._secret = secret
        self._lifetime = lifetime

    @classmethod
    def from_settings(cls, settings: Settings) -> TokenSigner:
        secret = settings.auth_secret
        if secret is None:
            # Production refuses to start without a secret, so this is local use:
            # a random one is safe and only means signing in again after a restart.
            _logger.warning("auth.secret.ephemeral")
            secret = secrets.token_hex(32)
        return cls(secret=secret, lifetime=datetime.timedelta(hours=settings.auth_session_hours))

    @property
    def max_age_seconds(self) -> int:
        return int(self._lifetime.total_seconds())

    def issue(self, kind: PrincipalKind, subject: uuid.UUID) -> str:
        now = datetime.datetime.now(datetime.UTC)
        return jwt.encode(
            {
                "sub": str(subject),
                "kind": kind,
                "aud": _AUDIENCE,
                "iat": now,
                "exp": now + self._lifetime,
            },
            self._secret,
            algorithm=_ALGORITHM,
        )

    def verify(self, token: str) -> SessionClaims | None:
        """Return the claims of a valid, unexpired token, or ``None``."""
        try:
            payload = jwt.decode(
                token,
                self._secret,
                algorithms=[_ALGORITHM],
                audience=_AUDIENCE,
                options={"require": ["sub", "exp", "aud"]},
            )
            kind = payload["kind"]
            subject = uuid.UUID(payload["sub"])
        except (jwt.PyJWTError, KeyError, ValueError):
            return None
        if kind not in ("patient", "guest"):
            return None
        return SessionClaims(kind=kind, subject=subject)
