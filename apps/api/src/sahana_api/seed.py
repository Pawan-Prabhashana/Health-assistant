"""Idempotent demo data.

Run with ``python -m sahana_api.seed``. Patients are upserted by phone and their
appointments replaced, so running it again never duplicates anything and keeps the
"upcoming" appointments in the future. Every person here is invented.
"""

from __future__ import annotations

import asyncio
import datetime
from dataclasses import dataclass, field
from zoneinfo import ZoneInfo

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from sahana_api.config import Settings, get_settings
from sahana_api.db.engine import Database
from sahana_api.logging import configure_logging, get_logger
from sahana_api.models.appointment import Appointment
from sahana_api.models.enums import AppointmentStatus
from sahana_api.phone import normalize_phone
from sahana_api.repositories.appointments import AppointmentRepository
from sahana_api.repositories.patients import PatientRepository

_logger = get_logger("sahana_api.seed")


@dataclass(frozen=True)
class SeedAppointment:
    """An appointment defined relative to the day of seeding, in hospital time."""

    department: str
    offset_days: int
    status: AppointmentStatus
    at: datetime.time = datetime.time(9, 30)
    notes: str | None = None


@dataclass(frozen=True)
class SeedPatient:
    """A patient plus the appointments to (re)create for them."""

    full_name: str
    phone: str
    appointments: list[SeedAppointment] = field(default_factory=list)


SEED_PATIENTS: list[SeedPatient] = [
    SeedPatient(
        full_name="John Doe",
        phone="+94771234567",
        appointments=[
            SeedAppointment("Cardiology", offset_days=7, status=AppointmentStatus.SCHEDULED),
            SeedAppointment(
                "General Medicine", offset_days=-21, status=AppointmentStatus.COMPLETED
            ),
        ],
    ),
    SeedPatient(full_name="Donva J.", phone="+94772345678"),
    SeedPatient(
        full_name="Nimal Perera",
        phone="+94711234567",
        appointments=[
            SeedAppointment(
                "Dermatology",
                offset_days=1,
                status=AppointmentStatus.SCHEDULED,
                at=datetime.time(14, 0),
            ),
            SeedAppointment(
                "General Medicine", offset_days=-40, status=AppointmentStatus.COMPLETED
            ),
        ],
    ),
    SeedPatient(
        full_name="Kamala Silva",
        phone="+94761234567",
        appointments=[
            SeedAppointment("Orthopedics", offset_days=-10, status=AppointmentStatus.NO_SHOW),
        ],
    ),
    SeedPatient(full_name="Sunil Fernando", phone="+94701234567"),
]


async def seed_database(
    session: AsyncSession, *, now: datetime.datetime, zone: ZoneInfo
) -> tuple[int, int]:
    """Seed patients and appointments. Returns how many of each are present after."""
    patients = PatientRepository(session)
    appointments = AppointmentRepository(session)
    today = now.astimezone(zone).date()

    appointment_count = 0
    for spec in SEED_PATIENTS:
        patient, _created = await patients.upsert_by_phone(
            normalize_phone(spec.phone), spec.full_name
        )
        await session.execute(delete(Appointment).where(Appointment.patient_id == patient.id))
        for item in spec.appointments:
            day = today + datetime.timedelta(days=item.offset_days)
            await appointments.add(
                patient.id,
                item.department,
                datetime.datetime.combine(day, item.at, tzinfo=zone).astimezone(datetime.UTC),
                status=item.status,
                notes=item.notes,
            )
            appointment_count += 1
    return len(SEED_PATIENTS), appointment_count


async def seed(settings: Settings) -> None:
    """Open the database and seed it in one transaction."""
    database = Database.from_settings(settings)
    try:
        async with database.sessionmaker() as session:
            patients, appointments = await seed_database(
                session, now=datetime.datetime.now(datetime.UTC), zone=settings.timezone
            )
            await session.commit()
        _logger.info("seed.completed", patients=patients, appointments=appointments)
    finally:
        await database.dispose()


if __name__ == "__main__":
    configure_logging(get_settings())
    asyncio.run(seed(get_settings()))
