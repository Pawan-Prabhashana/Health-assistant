"""Conversation-thread endpoints, scoped to the caller who owns them."""

from __future__ import annotations

import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from sahana_api.auth.principal import CurrentPrincipal
from sahana_api.config import Settings
from sahana_api.db.session import get_session
from sahana_api.errors import ConflictError, NotFoundError, UnauthenticatedError
from sahana_api.repositories.sessions import SessionRepository
from sahana_api.schemas.chat import ChatMessageResponse
from sahana_api.schemas.common import DEFAULT_LIMIT, MAX_LIMIT, ErrorEnvelope
from sahana_api.schemas.sessions import SessionCreate, SessionDetailResponse, SessionResponse

_SIGN_IN: dict[int | str, dict[str, Any]] = {status.HTTP_401_UNAUTHORIZED: {"model": ErrorEnvelope}}
_NOT_FOUND: dict[int | str, dict[str, Any]] = {status.HTTP_404_NOT_FOUND: {"model": ErrorEnvelope}}

router = APIRouter(prefix="/sessions", tags=["sessions"], responses=_SIGN_IN)

SessionDep = Annotated[AsyncSession, Depends(get_session)]


@router.post(
    "",
    response_model=SessionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a conversation thread",
)
async def create_session(
    payload: SessionCreate, principal: CurrentPrincipal, session: SessionDep, request: Request
) -> SessionResponse:
    """Create a thread owned by the caller, up to ``max_sessions_per_patient``."""
    settings: Settings = request.app.state.settings
    repository = SessionRepository(session)
    if await repository.count_owned(principal) >= settings.max_sessions_per_patient:
        raise ConflictError(
            "session_limit_reached",
            f"you can keep at most {settings.max_sessions_per_patient} conversations; "
            "delete one to start another",
        )
    try:
        async with session.begin_nested():
            thread = await repository.create(principal, payload.title)
    except IntegrityError as exc:
        # The cookie outlived the account, which was erased from another device.
        raise UnauthenticatedError from exc
    return SessionResponse.model_validate(thread)


@router.get("", response_model=list[SessionResponse], summary="List your conversation threads")
async def list_sessions(
    principal: CurrentPrincipal,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=MAX_LIMIT)] = DEFAULT_LIMIT,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[SessionResponse]:
    """List the caller's threads, most recently used first."""
    threads = await SessionRepository(session).list_owned(principal, limit=limit, offset=offset)
    return [SessionResponse.model_validate(thread) for thread in threads]


@router.get(
    "/{session_id}",
    response_model=SessionDetailResponse,
    responses=_NOT_FOUND,
    summary="Fetch one of your threads",
)
async def get_session_by_id(
    session_id: uuid.UUID,
    principal: CurrentPrincipal,
    session: SessionDep,
    include: Annotated[Literal["messages"] | None, Query()] = None,
) -> SessionDetailResponse:
    """Fetch a thread; ``?include=messages`` embeds its messages."""
    with_messages = include == "messages"
    thread = await SessionRepository(session).get_owned(
        session_id, principal, with_messages=with_messages
    )
    if thread is None:
        raise NotFoundError("session")
    return SessionDetailResponse(
        id=thread.id,
        title=thread.title,
        created_at=thread.created_at,
        updated_at=thread.updated_at,
        messages=(
            [ChatMessageResponse.model_validate(message) for message in thread.messages]
            if with_messages
            else None
        ),
    )


@router.delete(
    "/{session_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=_NOT_FOUND,
    summary="Delete one of your threads",
)
async def delete_session(
    session_id: uuid.UUID, principal: CurrentPrincipal, session: SessionDep
) -> Response:
    """Delete a thread and its messages."""
    if not await SessionRepository(session).delete_owned(session_id, principal):
        raise NotFoundError("session")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
