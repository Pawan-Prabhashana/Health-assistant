"""A write must be saved before the caller is told it succeeded."""

from __future__ import annotations

from types import TracebackType
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from starlette.types import Message, Receive, Scope, Send

from sahana_api.db.session import SessionDep


class _RecordingSession:
    def __init__(self, events: list[str], *, fail: bool) -> None:
        self._events = events
        self._fail = fail

    async def __aenter__(self) -> _RecordingSession:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self._events.append("closed")

    async def commit(self) -> None:
        if self._fail:
            raise ConnectionError("database went away")
        self._events.append("committed")

    async def rollback(self) -> None:
        self._events.append("rolled back")


class _RecordingDatabase:
    def __init__(self, events: list[str], *, fail: bool = False) -> None:
        self._events = events
        self._fail = fail

    def sessionmaker(self) -> Any:
        return _RecordingSession(self._events, fail=self._fail)


async def _create(events: list[str], *, fail: bool = False) -> int:
    app = FastAPI()
    app.state.db = _RecordingDatabase(events, fail=fail)

    @app.post("/things", status_code=201)
    async def create_thing(session: SessionDep) -> dict[str, bool]:
        return {"created": True}

    async def recorded(scope: Scope, receive: Receive, send: Send) -> None:
        async def recording_send(message: Message) -> None:
            if message["type"] == "http.response.start":
                events.append("answered")
            await send(message)

        await app(scope, receive, recording_send)

    transport = ASGITransport(app=recorded, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return (await client.post("/things")).status_code


@pytest.mark.asyncio
async def test_commit_happens_before_the_response() -> None:
    events: list[str] = []
    assert await _create(events) == 201
    assert events == ["committed", "closed", "answered"]


@pytest.mark.asyncio
async def test_failed_commit_is_not_reported_as_success() -> None:
    assert await _create([], fail=True) == 500
