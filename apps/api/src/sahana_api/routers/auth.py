"""Sign-in endpoints: guest access, one-time codes, and sign-out."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from sahana_api.auth.codes import SignInCodes
from sahana_api.auth.delivery import CodeDeliveryError, CodeSender
from sahana_api.auth.tokens import SESSION_COOKIE, PrincipalKind, TokenSigner
from sahana_api.config import Settings
from sahana_api.db.session import get_session
from sahana_api.errors import InvalidCodeError, ServiceUnavailableError
from sahana_api.logging import get_logger
from sahana_api.ratelimit import RateLimiter
from sahana_api.repositories.patients import PatientRepository
from sahana_api.repositories.sessions import SessionRepository
from sahana_api.schemas.auth import CallerResponse, CodeRequest, CodeResponse, CodeVerify
from sahana_api.schemas.common import ErrorEnvelope
from sahana_api.schemas.patients import PatientResponse

router = APIRouter(prefix="/auth", tags=["auth"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]

_logger = get_logger("sahana_api.auth")


def _set_cookie(request: Request, response: Response, kind: PrincipalKind, sub: uuid.UUID) -> None:
    signer: TokenSigner = request.app.state.tokens
    settings: Settings = request.app.state.settings
    response.set_cookie(
        SESSION_COOKIE,
        signer.issue(kind, sub),
        max_age=signer.max_age_seconds,
        httponly=True,
        secure=settings.auth_cookie_secure,
        samesite="strict",
        path="/",
    )


def _codes(request: Request, session: AsyncSession) -> SignInCodes:
    settings: Settings = request.app.state.settings
    return SignInCodes(
        session,
        ttl_seconds=settings.auth_code_ttl_seconds,
        max_attempts=settings.auth_code_max_attempts,
    )


@router.get("/session", response_model=CallerResponse, summary="Who is signed in")
async def current_session(request: Request, session: SessionDep) -> CallerResponse:
    """Describe the caller. Unlike the protected endpoints, this never returns a 401."""
    signer: TokenSigner = request.app.state.tokens
    claims = signer.verify(request.cookies.get(SESSION_COOKIE, ""))
    if claims is None:
        return CallerResponse(kind="none")
    if claims.kind == "guest":
        return CallerResponse(kind="guest")
    patient = await PatientRepository(session).get_by_id(claims.subject)
    if patient is None:
        return CallerResponse(kind="none")
    return CallerResponse(kind="patient", patient=PatientResponse.model_validate(patient))


@router.post("/guest", status_code=status.HTTP_204_NO_CONTENT, summary="Start an anonymous session")
async def start_guest(request: Request) -> Response:
    """Let someone ask general questions without an account. Guests cannot see records."""
    limiter: RateLimiter = request.app.state.rate_limiter
    await limiter.enforce_auth(request)
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    _set_cookie(request, response, "guest", uuid.uuid4())
    return response


@router.post(
    "/code",
    response_model=CodeResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Send a one-time sign-in code",
)
async def request_code(payload: CodeRequest, request: Request, session: SessionDep) -> CodeResponse:
    """Send a code to the number. The reply never reveals whether it is registered."""
    limiter: RateLimiter = request.app.state.rate_limiter
    await limiter.enforce_code_request(request, payload.phone)
    settings: Settings = request.app.state.settings
    sender: CodeSender = request.app.state.code_sender

    code = await _codes(request, session).issue(payload.phone)
    await session.commit()
    try:
        visible_code = await sender.send(payload.phone, code)
    except CodeDeliveryError as exc:
        raise ServiceUnavailableError(
            "sign-in codes cannot be sent right now; please try again later"
        ) from exc
    return CodeResponse(expires_in=settings.auth_code_ttl_seconds, demo_code=visible_code)


@router.post(
    "/verify",
    response_model=PatientResponse,
    responses={status.HTTP_400_BAD_REQUEST: {"model": ErrorEnvelope}},
    summary="Exchange a code for a signed-in session",
)
async def verify_code(
    payload: CodeVerify, request: Request, response: Response, session: SessionDep
) -> PatientResponse:
    """Verify the code, create the patient on first sign-in, and set the session cookie."""
    limiter: RateLimiter = request.app.state.rate_limiter
    await limiter.enforce_auth(request)

    accepted = await _codes(request, session).redeem(payload.phone, payload.code)
    # Commit before deciding: a raised error rolls back, and a rolled-back attempt
    # counter would allow unlimited guesses.
    await session.commit()
    if not accepted:
        _logger.info("auth.code.rejected")
        raise InvalidCodeError

    patient, created = await PatientRepository(session).upsert_by_phone(
        payload.phone, payload.full_name
    )
    signer: TokenSigner = request.app.state.tokens
    claims = signer.verify(request.cookies.get(SESSION_COOKIE, ""))
    if claims is not None and claims.kind == "guest":
        await SessionRepository(session).claim_guest_threads(claims.subject, patient.id)
    await session.commit()

    _set_cookie(request, response, "patient", patient.id)
    _logger.info("auth.signed_in", new_patient=created)
    return PatientResponse.model_validate(patient)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, summary="End the session")
async def sign_out() -> Response:
    """Clear the session cookie."""
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    response.delete_cookie(SESSION_COOKIE, path="/", httponly=True, samesite="strict")
    return response
