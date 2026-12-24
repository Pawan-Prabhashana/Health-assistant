"""Coordination between the five tasks that run at the start of a chat turn.

The tasks run in parallel, but two facts are worth sharing the moment they are
known: the recent conversation, which lets the classifiers understand a follow-up
such as "and on Sundays?", and that the outcome is already settled, which lets the
slow router stop early on a refusal, an emergency, or a cache hit.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Sequence

from sahana_api.llm.base import Message


class Turn:
    """Per-request signals shared by the fan-out nodes."""

    def __init__(self) -> None:
        self._history: asyncio.Future[list[Message]] = asyncio.get_running_loop().create_future()
        self._settled = asyncio.Event()

    def publish_history(self, messages: Sequence[Message]) -> None:
        if not self._history.done():
            self._history.set_result(list(messages))

    async def history(self) -> list[Message]:
        return await asyncio.shield(self._history)

    def settle(self) -> None:
        """Announce that the router's answer can no longer affect the outcome."""
        self._settled.set()

    async def unless_settled[T](self, work: Awaitable[T]) -> T | None:
        """Await ``work``, or cancel it and return ``None`` if the turn settles first."""
        task = asyncio.ensure_future(work)
        settled = asyncio.ensure_future(self._settled.wait())
        try:
            await asyncio.wait({task, settled}, return_when=asyncio.FIRST_COMPLETED)
            if task.done():
                return task.result()
            return None
        finally:
            for pending in (task, settled):
                if not pending.done():
                    pending.cancel()
            await asyncio.gather(task, settled, return_exceptions=True)
