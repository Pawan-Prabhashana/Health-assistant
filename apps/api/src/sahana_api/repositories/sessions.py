"""Session repository. Every read and write is scoped to the owning principal."""

from __future__ import annotations

import datetime
import uuid
from collections.abc import Sequence

from sqlalchemy import ColumnElement, delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from sahana_api.auth.principal import Principal
from sahana_api.models.message import Message
from sahana_api.models.session import DEFAULT_SESSION_TITLE, Session

_TITLE_CHARS = 60


def _owned_by(principal: Principal) -> ColumnElement[bool]:
    if principal.patient_id is not None:
        return Session.patient_id == principal.patient_id
    return Session.guest_id == principal.guest_id


def _title_from(message: str) -> str:
    """Name a thread after its opening message, cut at a word boundary."""
    line = " ".join(message.split())
    if len(line) <= _TITLE_CHARS:
        return line
    return line[:_TITLE_CHARS].rsplit(" ", 1)[0].rstrip(".,;:") + "…"


class SessionRepository:
    """Data access for conversation threads."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(self, principal: Principal, title: str | None = None) -> Session:
        thread = Session(
            patient_id=principal.patient_id,
            guest_id=principal.guest_id,
            title=title or DEFAULT_SESSION_TITLE,
        )
        self._session.add(thread)
        await self._session.flush()
        return thread

    async def get_owned(
        self, session_id: uuid.UUID, principal: Principal, *, with_messages: bool = False
    ) -> Session | None:
        """Return the thread if ``principal`` owns it. Others look the same as absent."""
        query = select(Session).where(Session.id == session_id, _owned_by(principal))
        if with_messages:
            query = query.options(selectinload(Session.messages))
        return (await self._session.execute(query)).scalar_one_or_none()

    async def get_for_memory(self, session_id: uuid.UUID) -> Session | None:
        """Return a thread already authorised by the caller, for recall and summaries."""
        return await self._session.get(Session, session_id)

    async def list_owned(
        self, principal: Principal, *, limit: int, offset: int
    ) -> Sequence[Session]:
        """Return the principal's threads, most recently used first."""
        result = await self._session.execute(
            select(Session)
            .where(_owned_by(principal))
            .order_by(Session.updated_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return result.scalars().all()

    async def count_owned(self, principal: Principal) -> int:
        result = await self._session.execute(
            select(func.count()).select_from(Session).where(_owned_by(principal))
        )
        return int(result.scalar_one())

    async def delete_owned(self, session_id: uuid.UUID, principal: Principal) -> bool:
        thread = await self.get_owned(session_id, principal)
        if thread is None:
            return False
        await self._session.delete(thread)
        await self._session.flush()
        return True

    async def claim_guest_threads(self, guest_id: uuid.UUID, patient_id: uuid.UUID) -> None:
        """Move a guest's threads to the patient they signed in as."""
        await self._session.execute(
            update(Session)
            .where(Session.guest_id == guest_id)
            .values(guest_id=None, patient_id=patient_id)
        )

    async def record_activity(self, session_id: uuid.UUID, user_message: str | None) -> None:
        """Mark a thread as used, naming it after the first message it is given."""
        thread = await self._session.get(Session, session_id)
        if thread is None:
            return
        if user_message is not None and thread.title == DEFAULT_SESSION_TITLE:
            thread.title = _title_from(user_message)
        thread.updated_at = datetime.datetime.now(datetime.UTC)
        await self._session.flush()

    async def set_summary(
        self, session_id: uuid.UUID, summary: str, *, summarized_messages: int
    ) -> None:
        thread = await self._session.get(Session, session_id)
        if thread is None:
            return
        thread.summary = summary
        thread.summary_updated_at = datetime.datetime.now(datetime.UTC)
        thread.summarized_messages = summarized_messages
        await self._session.flush()

    async def clear_memory(self, session_id: uuid.UUID, principal: Principal) -> bool:
        """Delete a thread's messages and summary, keeping the thread itself."""
        thread = await self.get_owned(session_id, principal)
        if thread is None:
            return False
        await self._session.execute(delete(Message).where(Message.session_id == session_id))
        thread.summary = None
        thread.summary_updated_at = None
        thread.summarized_messages = 0
        await self._session.flush()
        return True
