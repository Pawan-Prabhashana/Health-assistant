"""Patient request and response schemas."""

from __future__ import annotations

import datetime
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator

from sahana_api.models.enums import AppointmentStatus, PatientStatus


class PatientUpdate(BaseModel):
    """Body for ``PATCH /patients/me``."""

    full_name: str = Field(min_length=1, max_length=200)

    @field_validator("full_name")
    @classmethod
    def _strip_name(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("name must not be blank")
        return stripped


class PatientResponse(BaseModel):
    """The signed-in patient's own record."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    mrn: str
    phone: str
    full_name: str
    status: PatientStatus
    created_at: datetime.datetime


class AppointmentResponse(BaseModel):
    """One of the signed-in patient's appointments."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    department: str
    status: AppointmentStatus
    scheduled_for: datetime.datetime
