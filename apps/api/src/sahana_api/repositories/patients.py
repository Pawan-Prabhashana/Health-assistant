"""Patient repository."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from sahana_api.models.patient import Patient

# Used until a new patient supplies a name.
DEFAULT_PATIENT_NAME = "Guest patient"


class PatientRepository:
    """Data access for the patient aggregate."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, patient_id: uuid.UUID) -> Patient | None:
        return await self._session.get(Patient, patient_id)

    async def get_by_phone(self, phone: str) -> Patient | None:
        result = await self._session.execute(select(Patient).where(Patient.phone == phone))
        return result.scalar_one_or_none()

    async def upsert_by_phone(self, phone: str, full_name: str | None) -> tuple[Patient, bool]:
        """Return the patient for a verified ``phone``, creating it if needed.

        A supplied name replaces the stored one. The second value is ``True`` when
        the patient was created. Safe against two sign-ins racing on a new number.
        """
        existing = await self.get_by_phone(phone)
        if existing is None:
            inserted = await self._session.execute(
                insert(Patient)
                .values(id=uuid.uuid4(), phone=phone, full_name=full_name or DEFAULT_PATIENT_NAME)
                .on_conflict_do_nothing(index_elements=[Patient.phone])
                .returning(Patient.id)
            )
            created = inserted.scalar_one_or_none() is not None
            patient = await self.get_by_phone(phone)
            if patient is None:  # pragma: no cover - the row was inserted just above
                raise RuntimeError("patient vanished during sign-in")
            return patient, created
        if full_name is not None and full_name != existing.full_name:
            existing.full_name = full_name
            await self._session.flush()
        return existing, False

    async def delete_by_id(self, patient_id: uuid.UUID) -> bool:
        """Hard-delete a patient with their appointments, threads, and messages."""
        patient = await self.get_by_id(patient_id)
        if patient is None:
            return False
        await self._session.delete(patient)
        await self._session.flush()
        return True
