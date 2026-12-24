"""Domain exceptions and the consistent error-envelope handlers.

Every error response shares the :class:`~sahana_api.schemas.common.ErrorEnvelope`
shape. Handlers deliberately avoid echoing submitted values so personal data
(phone, name) never leaks into an error body.
"""

from __future__ import annotations

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from openai import OpenAIError
from starlette.exceptions import HTTPException as StarletteHTTPException

from sahana_api.db.engine import DatabaseNotConfiguredError
from sahana_api.llm.base import LLMError
from sahana_api.logging import get_logger
from sahana_api.metrics import record_error
from sahana_api.ratelimit import RateLimitExceededError
from sahana_api.schemas.common import ErrorDetail, ErrorEnvelope, FieldError

_logger = get_logger("sahana_api.errors")

ASSISTANT_UNAVAILABLE = (
    "The assistant is not available right now. Please try again in a moment, or contact "
    "the hospital directly."
)


class UnauthenticatedError(Exception):
    """Raised when a request has no valid session, or needs a signed-in patient."""


class InvalidCodeError(Exception):
    """Raised for a wrong, expired, or exhausted sign-in code."""


class NotFoundError(Exception):
    """Raised when a requested resource does not exist."""

    def __init__(self, resource: str) -> None:
        super().__init__(f"{resource} not found")
        self.resource = resource


class ServiceUnavailableError(Exception):
    """Raised when a required capability is not configured (surfaced as 503)."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class ConflictError(Exception):
    """Raised when a request violates a resource cap or invariant (surfaced as 409)."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _envelope(code: str, message: str, fields: list[FieldError] | None = None) -> dict[str, object]:
    """Serialize an error envelope to a JSON-ready dict."""
    detail = ErrorDetail(code=code, message=message, fields=fields or [])
    return ErrorEnvelope(error=detail).model_dump()


def register_exception_handlers(app: FastAPI) -> None:
    """Attach the error-envelope handlers to ``app``."""

    @app.exception_handler(UnauthenticatedError)
    async def _unauthenticated(_request: Request, _exc: UnauthenticatedError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_401_UNAUTHORIZED,
            content=_envelope("unauthenticated", "sign in to continue"),
        )

    @app.exception_handler(InvalidCodeError)
    async def _invalid_code(_request: Request, _exc: InvalidCodeError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content=_envelope(
                "invalid_code", "That code is wrong or has expired. Check it or request a new one."
            ),
        )

    @app.exception_handler(LLMError)
    @app.exception_handler(OpenAIError)
    async def _llm_failed(_request: Request, exc: Exception) -> JSONResponse:
        _logger.warning("chat.model_unavailable", error=type(exc).__name__)
        record_error("model_unavailable")
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=_envelope("assistant_unavailable", ASSISTANT_UNAVAILABLE),
        )

    @app.exception_handler(Exception)
    async def _unexpected(_request: Request, exc: Exception) -> JSONResponse:
        _logger.error("request.failed", error=type(exc).__name__, exc_info=exc)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=_envelope("internal_error", "something went wrong"),
        )

    @app.exception_handler(NotFoundError)
    async def _not_found(_request: Request, exc: NotFoundError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content=_envelope("not_found", f"{exc.resource} not found"),
        )

    @app.exception_handler(DatabaseNotConfiguredError)
    async def _db_unconfigured(_request: Request, _exc: DatabaseNotConfiguredError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=_envelope("database_unavailable", "database is not configured"),
        )

    @app.exception_handler(ServiceUnavailableError)
    async def _service_unavailable(_request: Request, exc: ServiceUnavailableError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=_envelope("service_unavailable", exc.message),
        )

    @app.exception_handler(ConflictError)
    async def _conflict(_request: Request, exc: ConflictError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content=_envelope(exc.code, exc.message),
        )

    @app.exception_handler(RateLimitExceededError)
    async def _rate_limited(_request: Request, exc: RateLimitExceededError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            content=_envelope("rate_limited", "too many requests; please slow down"),
            headers={"Retry-After": str(exc.retry_after)},
        )

    @app.exception_handler(RequestValidationError)
    async def _validation(_request: Request, exc: RequestValidationError) -> JSONResponse:
        fields = [
            FieldError(
                field=".".join(str(part) for part in error["loc"] if part != "body") or "body",
                message=str(error["msg"]),
            )
            for error in exc.errors()
        ]
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content=_envelope("validation_error", "request validation failed", fields),
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
        message = exc.detail if isinstance(exc.detail, str) else "request failed"
        return JSONResponse(
            status_code=exc.status_code,
            content=_envelope("http_error", message),
        )
