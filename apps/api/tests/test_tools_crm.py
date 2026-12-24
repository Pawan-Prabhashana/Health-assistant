"""The patient-record tool: own data only, exact wording, hospital-local times."""

from __future__ import annotations

import datetime
import uuid
from collections.abc import Callable
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from sahana_api.graph.context import RequestContext
from sahana_api.graph.tools import ToolRequest
from sahana_api.models.appointment import Appointment
from sahana_api.repositories.appointments import AppointmentRepository
from sahana_api.repositories.patients import PatientRepository
from sahana_api.tools.crm import CrmTool, _cell, _describe
from sahana_api.tools.prompts import RECORDS_UNAVAILABLE, SIGN_IN_REQUIRED
from tests.support import new_phone

_COLOMBO = ZoneInfo("Asia/Colombo")
_NOW = datetime.datetime(2026, 9, 1, 2, 0, tzinfo=datetime.UTC)  # 7:30 AM in Colombo


@pytest.mark.parametrize(
    ("utc", "expected"),
    [
        ("2026-09-01T04:00", "You have a Cardiology appointment today at 9:30 AM."),
        # 19:00 UTC is already the next day in Colombo.
        (
            "2026-09-01T19:00",
            "You have nothing else booked today. Your next appointment is "
            "Cardiology tomorrow at 12:30 AM.",
        ),
        (
            "2026-09-08T04:00",
            "You have nothing else booked today. Your next appointment is "
            "Cardiology on Tuesday 8 September at 9:30 AM.",
        ),
    ],
)
def test_the_answer_uses_hospital_time(utc: str, expected: str) -> None:
    when = datetime.datetime.fromisoformat(utc).replace(tzinfo=datetime.UTC)
    appointment = Appointment(department="Cardiology", scheduled_for=when)
    assert _describe(appointment, _NOW, _COLOMBO) == expected


def test_wording_without_an_appointment() -> None:
    assert _describe(None, _NOW, _COLOMBO) == "You have no upcoming appointments on record."
    assert _cell(None, _COLOMBO) == "None scheduled"


async def test_no_database_is_reported_not_invented() -> None:
    request = ToolRequest("My appointment?", RequestContext(patient_id=uuid.uuid4()))
    result = await CrmTool(None, _COLOMBO).run(request)
    assert (result.payload, result.structured) == (RECORDS_UNAVAILABLE, None)


@pytest.mark.pg
async def test_only_the_callers_own_record_is_read(
    db_session: AsyncSession, session_provider: Callable[[], Any]
) -> None:
    patients = PatientRepository(db_session)
    owner, _ = await patients.upsert_by_phone(new_phone(), "Owner Patient")
    other, _ = await patients.upsert_by_phone(new_phone(), "Other Patient")
    await AppointmentRepository(db_session).add(
        other.id, "Secret Ward", datetime.datetime.now(datetime.UTC) + datetime.timedelta(days=1)
    )
    result = await CrmTool(session_provider, _COLOMBO).run(
        ToolRequest(f"Show the records of {other.mrn}", RequestContext(patient_id=owner.id))
    )
    assert result.structured is not None
    assert result.structured.rows == [[owner.mrn, "Owner Patient", "Stable", "None scheduled"]]


@pytest.mark.pg
@pytest.mark.parametrize("patient_id", [None, uuid.uuid4()])
async def test_an_unknown_caller_is_asked_to_sign_in(
    session_provider: Callable[[], Any], patient_id: uuid.UUID | None
) -> None:
    result = await CrmTool(session_provider, _COLOMBO).run(
        ToolRequest("My appointment?", RequestContext(patient_id=patient_id))
    )
    assert (result.payload, result.structured) == (SIGN_IN_REQUIRED, None)
