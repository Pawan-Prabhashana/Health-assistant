"""Health and configuration endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status

from sahana_api.config import Settings
from sahana_api.readiness import ReadinessRegistry
from sahana_api.schemas.health import (
    ConfigResponse,
    Features,
    LivenessResponse,
    ReadinessResponse,
)
from sahana_api.version import __version__

router = APIRouter()


def get_readiness_registry(request: Request) -> ReadinessRegistry:
    """Return the readiness registry attached to the application state."""
    registry: ReadinessRegistry = request.app.state.readiness
    return registry


ReadinessDep = Annotated[ReadinessRegistry, Depends(get_readiness_registry)]


@router.get(
    "/health/live", response_model=LivenessResponse, summary="Liveness probe", tags=["health"]
)
async def liveness() -> LivenessResponse:
    """Report that the process is running. Performs no dependency work."""
    return LivenessResponse()


@router.get(
    "/health/ready",
    response_model=ReadinessResponse,
    summary="Readiness probe",
    tags=["health"],
    responses={status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ReadinessResponse}},
)
async def readiness(registry: ReadinessDep, response: Response) -> ReadinessResponse:
    """Run every dependency check. Returns ``503`` when any of them fails."""
    result = await registry.evaluate()
    if not result.ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return result


@router.get(
    "/config",
    response_model=ConfigResponse,
    summary="Non-secret runtime configuration",
    tags=["config"],
)
async def config(request: Request) -> ConfigResponse:
    """Return what the interface needs to describe this deployment. Never any secret."""
    settings: Settings = request.app.state.settings
    has_store = settings.qdrant_url is not None
    return ConfigResponse(
        app_name=settings.app_name,
        app_env=settings.app_env,
        version=__version__,
        hospital_name=settings.hospital_name,
        hospital_timezone=settings.hospital_timezone,
        assistant_mode=settings.resolved_llm_mode,
        features=Features(
            patient_records=settings.database_url is not None,
            knowledge_base=has_store,
            answer_cache=has_store,
            web_search=settings.resolved_tavily_mode != "off",
        ),
    )
