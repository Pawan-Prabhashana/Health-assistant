"""Who is calling, resolved from the session cookie on every request.

Identity never comes from a request body, path, or query string. Handlers take a
principal and scope their queries to it, so there is no parameter to tamper with.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request

from sahana_api.auth.tokens import SESSION_COOKIE, TokenSigner
from sahana_api.errors import UnauthenticatedError


@dataclass(frozen=True)
class Principal:
    """A signed-in patient or an anonymous guest. Exactly one id is set."""

    patient_id: uuid.UUID | None = None
    guest_id: uuid.UUID | None = None

    @property
    def rate_limit_key(self) -> str:
        if self.patient_id is not None:
            return f"patient:{self.patient_id}"
        return f"guest:{self.guest_id}"


def get_principal(request: Request) -> Principal:
    """Return the caller, or raise a 401 when there is no valid session."""
    signer: TokenSigner = request.app.state.tokens
    token = request.cookies.get(SESSION_COOKIE)
    claims = signer.verify(token) if token else None
    if claims is None:
        raise UnauthenticatedError
    if claims.kind == "patient":
        return Principal(patient_id=claims.subject)
    return Principal(guest_id=claims.subject)


CurrentPrincipal = Annotated[Principal, Depends(get_principal)]


def get_patient_id(principal: CurrentPrincipal) -> uuid.UUID:
    """Return the signed-in patient's id. Guests get the same 401 as strangers."""
    if principal.patient_id is None:
        raise UnauthenticatedError
    return principal.patient_id


CurrentPatientId = Annotated[uuid.UUID, Depends(get_patient_id)]
