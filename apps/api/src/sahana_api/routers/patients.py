"""Patient endpoints. Each acts on the signed-in patient and takes no identifier."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from sahana_api.auth.principal import CurrentPatientId
from sahana_api.auth.tokens import SESSION_COOKIE
from sahana_api.db.session import get_session
from sahana_api.errors import UnauthenticatedError
from sahana_api.models.patient import Patient
from sahana_api.repositories.appointments import AppointmentRepository
from sahana_api.repositories.patients import PatientRepository
from sahana_api.schemas.common import ErrorEnvelope
from sahana_api.schemas.patients import AppointmentResponse, PatientResponse, PatientUpdate

_SIGN_IN: dict[int | str, dict[str, Any]] = {status.HTTP_401_UNAUTHORIZED: {"model": ErrorEnvelope}}

router = APIRouter(prefix="/patients/me", tags=["patients"], responses=_SIGN_IN)

SessionDep = Annotated[AsyncSession, Depends(get_session)]


async def _current_patient(patient_id: CurrentPatientId, session: SessionDep) -> Patient:
    """Load the caller. A token that outlives an erased record no longer signs in."""
    patient = await PatientRepository(session).get_by_id(patient_id)
    if patient is None:
        raise UnauthenticatedError
    return patient


PatientDep = Annotated[Patient, Depends(_current_patient)]


@router.get("", response_model=PatientResponse, summary="Read your own record")
async def get_me(patient: PatientDep) -> PatientResponse:
    return PatientResponse.model_validate(patient)


@router.patch("", response_model=PatientResponse, summary="Update your display name")
async def update_me(
    payload: PatientUpdate, patient: PatientDep, session: SessionDep
) -> PatientResponse:
    patient.full_name = payload.full_name
    await session.flush()
    return PatientResponse.model_validate(patient)


@router.get(
    "/appointments", response_model=list[AppointmentResponse], summary="List your appointments"
)
async def get_my_appointments(
    patient: PatientDep, session: SessionDep
) -> list[AppointmentResponse]:
    appointments = await AppointmentRepository(session).list_for_patient(patient.id)
    return [AppointmentResponse.model_validate(item) for item in appointments]


@router.delete(
    "", status_code=status.HTTP_204_NO_CONTENT, summary="Erase your record (PDPA erasure)"
)
async def erase_me(patient: PatientDep, session: SessionDep) -> Response:
    """Hard-delete the patient with every appointment, thread, and message."""
    await PatientRepository(session).delete_by_id(patient.id)
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    response.delete_cookie(SESSION_COOKIE, path="/", httponly=True, samesite="strict")
    return response
