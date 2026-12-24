"""One-time code issue and verification.

Only a salted hash of the code is stored, one live code per phone. A code is
single-use, expires in minutes, and is destroyed after a few wrong guesses, so a
six-digit space cannot be searched.
"""

from __future__ import annotations

import datetime
import hashlib
import hmac
import secrets

from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from sahana_api.models.sign_in_code import SignInCode

CODE_DIGITS = 6


def _now() -> datetime.datetime:
    return datetime.datetime.now(datetime.UTC)


def _hash(phone: str, code: str, salt: str) -> str:
    return hmac.new(salt.encode(), f"{phone}:{code}".encode(), hashlib.sha256).hexdigest()


class SignInCodes:
    """Issues and redeems sign-in codes against Postgres."""

    def __init__(self, session: AsyncSession, *, ttl_seconds: int, max_attempts: int) -> None:
        self._session = session
        self._ttl = datetime.timedelta(seconds=ttl_seconds)
        self._max_attempts = max_attempts

    async def issue(self, phone: str) -> str:
        """Create a fresh code for ``phone``, replacing any earlier one."""
        code = f"{secrets.randbelow(10**CODE_DIGITS):0{CODE_DIGITS}d}"
        salt = secrets.token_hex(16)
        values = {
            "code_hash": _hash(phone, code, salt),
            "salt": salt,
            "expires_at": _now() + self._ttl,
            "attempts": 0,
        }
        await self._session.execute(
            insert(SignInCode)
            .values(phone=phone, **values)
            .on_conflict_do_update(index_elements=[SignInCode.phone], set_=values)
        )
        await self._session.execute(delete(SignInCode).where(SignInCode.expires_at < _now()))
        return code

    async def redeem(self, phone: str, code: str) -> bool:
        """Consume the code for ``phone``. Returns whether it was correct.

        The attempt is counted in a single statement before the comparison, so
        parallel guesses cannot exceed the limit.
        """
        await self._session.execute(
            update(SignInCode)
            .where(SignInCode.phone == phone)
            .values(attempts=SignInCode.attempts + 1)
        )
        row = (
            await self._session.execute(
                select(SignInCode)
                .where(SignInCode.phone == phone)
                .execution_options(populate_existing=True)
            )
        ).scalar_one_or_none()
        if row is None:
            return False
        if row.attempts > self._max_attempts or row.expires_at <= _now():
            await self._session.delete(row)
            await self._session.flush()
            return False
        if not hmac.compare_digest(row.code_hash, _hash(phone, code, row.salt)):
            return False
        await self._session.delete(row)
        await self._session.flush()
        return True
