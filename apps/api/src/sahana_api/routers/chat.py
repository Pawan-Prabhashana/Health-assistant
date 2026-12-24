"""Chat endpoints: sync, streaming (SSE), history, summarize, and clear-memory."""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from sahana_api.auth.principal import CurrentPrincipal, Principal
from sahana_api.cag.cache import CagCache
from sahana_api.chat.service import (
    persist_turn,
    record_turn_metrics,
    schedule_cache_side_effects,
    schedule_memory_maintenance,
    stream_chat,
)
from sahana_api.config import Settings
from sahana_api.db.session import get_session
from sahana_api.errors import NotFoundError, ServiceUnavailableError
from sahana_api.graph.context import RequestContext
from sahana_api.graph.pipeline import CompiledPipeline, run_pipeline
from sahana_api.llm.base import ChatModel, ProviderNotConfiguredError
from sahana_api.llm.registry import ModelRegistry
from sahana_api.memory.recall import SessionProvider
from sahana_api.memory.summarize import summarize_session
from sahana_api.ratelimit import RateLimiter
from sahana_api.repositories.messages import MessageRepository
from sahana_api.repositories.sessions import SessionRepository
from sahana_api.schemas.chat import (
    ChatHistoryResponse,
    ChatMessageResponse,
    ChatRequest,
    ChatResponse,
    SummarizeResponse,
)
from sahana_api.schemas.common import DEFAULT_LIMIT, MAX_LIMIT, ErrorEnvelope

router = APIRouter(
    prefix="/chat",
    tags=["chat"],
    responses={status.HTTP_401_UNAUTHORIZED: {"model": ErrorEnvelope}},
)

SessionDep = Annotated[AsyncSession, Depends(get_session)]

_NOT_FOUND: dict[int | str, dict[str, Any]] = {status.HTTP_404_NOT_FOUND: {"model": ErrorEnvelope}}


def _pipeline(request: Request) -> CompiledPipeline:
    pipeline: CompiledPipeline | None = request.app.state.graph
    if pipeline is None:
        raise ServiceUnavailableError("chat pipeline is not configured")
    return pipeline


def _cag(request: Request) -> CagCache | None:
    cag: CagCache | None = request.app.state.cag
    return cag


def _settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def _session_provider(request: Request) -> SessionProvider | None:
    database = request.app.state.db
    if database is None:
        return None
    provider: SessionProvider = database.sessionmaker
    return provider


def _summary_model(request: Request, settings: Settings) -> ChatModel | None:
    """Resolve the cheap summary model, or ``None`` when it is not configured."""
    models: ModelRegistry | None = request.app.state.llm
    if models is None:
        return None
    try:
        return models.get_model(settings.summary_model_role)
    except ProviderNotConfiguredError:
        return None


async def _authorize_turn(
    request: Request, session: AsyncSession, session_id: uuid.UUID, principal: Principal
) -> None:
    """Rate-limit the caller and confirm they own the thread, then free the connection."""
    limiter: RateLimiter = request.app.state.rate_limiter
    await limiter.enforce_chat(principal.rate_limit_key)
    await _require_owned(session, session_id, principal)
    # A model can take seconds to answer, so do not hold a connection meanwhile.
    await session.commit()


async def _require_owned(
    session: AsyncSession, session_id: uuid.UUID, principal: Principal
) -> None:
    if await SessionRepository(session).get_owned(session_id, principal) is None:
        raise NotFoundError("session")


@router.post(
    "", response_model=ChatResponse, responses=_NOT_FOUND, summary="One synchronous chat turn"
)
async def chat(
    payload: ChatRequest,
    request: Request,
    principal: CurrentPrincipal,
    session: SessionDep,
    background: BackgroundTasks,
) -> ChatResponse:
    """Run the pipeline, save the turn, and return the result."""
    await _authorize_turn(request, session, payload.session_id, principal)
    settings = _settings(request)
    context = RequestContext(session_id=payload.session_id, patient_id=principal.patient_id)
    result = await run_pipeline(_pipeline(request), payload.message, context)
    await persist_turn(session, payload.session_id, payload.message, result)
    await session.commit()
    record_turn_metrics(result)
    schedule_cache_side_effects(background, _cag(request), settings, payload.message, result)
    schedule_memory_maintenance(
        background,
        _session_provider(request),
        _summary_model(request, settings),
        settings,
        payload.session_id,
    )
    return ChatResponse.from_result(result)


@router.post(
    "/stream",
    responses=_NOT_FOUND | {200: {"content": {"text/event-stream": {}}}},
    response_class=StreamingResponse,
    summary="One chat turn, streamed over SSE",
)
async def chat_stream(
    payload: ChatRequest, request: Request, principal: CurrentPrincipal, session: SessionDep
) -> StreamingResponse:
    """Stream the same pipeline as ``routing``/``delta``/``final``/``error`` events."""
    await _authorize_turn(request, session, payload.session_id, principal)
    settings = _settings(request)
    stream = stream_chat(
        pipeline=_pipeline(request),
        session_provider=_session_provider(request),
        cag=_cag(request),
        settings=settings,
        session_id=payload.session_id,
        message=payload.message,
        context=RequestContext(session_id=payload.session_id, patient_id=principal.patient_id),
        summary_model=_summary_model(request, settings),
    )
    return StreamingResponse(
        stream,
        media_type="text/event-stream",
        # Tell nginx and any other proxy to pass each frame on as it is produced.
        headers={"X-Accel-Buffering": "no", "Cache-Control": "no-cache"},
    )


@router.get(
    "/history",
    response_model=ChatHistoryResponse,
    responses=_NOT_FOUND,
    summary="Read a session's message history",
)
async def chat_history(
    principal: CurrentPrincipal,
    session: SessionDep,
    session_id: Annotated[uuid.UUID, Query(description="Session to read.")],
    limit: Annotated[int, Query(ge=1, le=MAX_LIMIT)] = DEFAULT_LIMIT,
    offset: Annotated[int, Query(ge=0, description="Messages to skip, newest first.")] = 0,
) -> ChatHistoryResponse:
    """Return one page of messages, oldest first. The first page is the latest one."""
    await _require_owned(session, session_id, principal)
    repo = MessageRepository(session)
    total = await repo.count_for_session(session_id)
    end = max(total - offset, 0)
    start = max(end - limit, 0)
    messages = await repo.list_for_session(session_id, limit=end - start, offset=start)
    return ChatHistoryResponse(
        session_id=session_id,
        total=total,
        messages=[ChatMessageResponse.model_validate(message) for message in messages],
    )


@router.post(
    "/summarize",
    response_model=SummarizeResponse,
    responses=_NOT_FOUND,
    summary="Refresh a session's rolling summary",
)
async def chat_summarize(
    request: Request,
    principal: CurrentPrincipal,
    session: SessionDep,
    session_id: Annotated[uuid.UUID, Query(description="Session to summarize.")],
) -> SummarizeResponse:
    """Compress the session's older turns into a bounded rolling summary."""
    limiter: RateLimiter = request.app.state.rate_limiter
    await limiter.enforce_chat(principal.rate_limit_key)
    await _require_owned(session, session_id, principal)
    models: ModelRegistry = request.app.state.llm
    try:
        model = models.get_model(_settings(request).summary_model_role)
    except ProviderNotConfiguredError as exc:
        raise ServiceUnavailableError("summary model is not configured") from exc
    summary = await summarize_session(
        session, model, session_id, keep_recent=_settings(request).memory_recall_turns
    )
    return SummarizeResponse(session_id=session_id, summary=summary, updated=summary is not None)


@router.delete(
    "/memory",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=_NOT_FOUND,
    summary="Clear a session's short-term memory",
)
async def chat_clear_memory(
    principal: CurrentPrincipal,
    session: SessionDep,
    session_id: Annotated[uuid.UUID, Query(description="Session to clear.")],
) -> Response:
    """Delete a session's messages and summary, keeping the session record."""
    cleared = await SessionRepository(session).clear_memory(session_id, principal)
    if not cleared:
        raise NotFoundError("session")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
