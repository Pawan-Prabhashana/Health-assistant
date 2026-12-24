"""Sign-in request and response schemas."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

from sahana_api.phone import NormalizedPhone
from sahana_api.schemas.patients import PatientResponse


class CallerResponse(BaseModel):
    """Who the session cookie belongs to. Having no session is a normal answer."""

    kind: Literal["none", "guest", "patient"]
    patient: PatientResponse | None = None


class CodeRequest(BaseModel):
    """Body for ``POST /auth/code``."""

    phone: NormalizedPhone = Field(description="Phone number in any format.", max_length=32)


class CodeResponse(BaseModel):
    """Confirms a code was sent. Identical whether or not the number is known."""

    expires_in: int = Field(description="Seconds until the code expires.")
    demo_code: str | None = Field(
        default=None, description="The code itself, only when demo delivery is configured."
    )


class CodeVerify(BaseModel):
    """Body for ``POST /auth/verify``."""

    phone: NormalizedPhone = Field(max_length=32)
    code: str = Field(pattern=r"^\d{6}$")
    full_name: str | None = Field(
        default=None, max_length=200, description="Display name, saved once verified."
    )

    @field_validator("full_name")
    @classmethod
    def _strip_name(cls, value: str | None) -> str | None:
        return (value.strip() or None) if value is not None else None
