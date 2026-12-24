"""Rate limiting for chat and sign-in.

Chat is limited per signed-in caller. Sign-in is limited per phone number, which
stops someone flooding a victim with codes, and per client address, which stops
one source trying many numbers. Keys are hashed, so the store holds no personal
data. The store is in process memory: several api replicas need a shared one.
"""

from __future__ import annotations

import hashlib
import math
import time

from limits import RateLimitItem, parse
from limits.aio.storage import MemoryStorage
from limits.aio.strategies import MovingWindowRateLimiter
from starlette.requests import Request

from sahana_api.config import Settings


class RateLimitExceededError(Exception):
    """Raised when a caller exceeds a configured limit."""

    def __init__(self, retry_after: int) -> None:
        super().__init__("rate limit exceeded")
        self.retry_after = retry_after


def client_ip(request: Request, *, trust_proxy: bool) -> str:
    """Return the caller's address.

    ``X-Real-IP`` is used only behind a proxy known to overwrite it. The first
    entry of ``X-Forwarded-For`` is supplied by the client, so it is never used.
    """
    if trust_proxy:
        real_ip = request.headers.get("x-real-ip")
        if real_ip:
            return real_ip.strip()
    return request.client.host if request.client is not None else "unknown"


class RateLimiter:
    """Moving-window limits over an in-memory store."""

    def __init__(self, settings: Settings) -> None:
        self._enabled = settings.rate_limit_enabled
        self._trust_proxy = settings.trust_proxy_headers
        self._chat = parse(settings.rate_limit_chat)
        self._per_phone = parse(settings.rate_limit_code_per_phone)
        self._per_ip = parse(settings.rate_limit_auth_per_ip)
        self._limiter = MovingWindowRateLimiter(MemoryStorage())

    async def enforce_chat(self, caller_key: str) -> None:
        await self._hit(self._chat, "chat", caller_key)

    async def enforce_code_request(self, request: Request, phone: str) -> None:
        await self.enforce_auth(request)
        await self._hit(self._per_phone, "code", phone)

    async def enforce_auth(self, request: Request) -> None:
        await self._hit(self._per_ip, "ip", client_ip(request, trust_proxy=self._trust_proxy))

    async def _hit(self, item: RateLimitItem, scope: str, value: str) -> None:
        if not self._enabled:
            return
        key = f"{scope}:{hashlib.sha256(value.encode()).hexdigest()[:32]}"
        if await self._limiter.hit(item, key):
            return
        stats = await self._limiter.get_window_stats(item, key)
        raise RateLimitExceededError(max(1, math.ceil(stats.reset_time - time.time())))
