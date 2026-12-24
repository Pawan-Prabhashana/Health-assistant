"""CRM tool path: the signed-in patient's own record, rendered without a model.

The patient id comes from the verified session, and it is the only id the tool ever
queries by, so another patient's data is out of reach. The whole reply is built from
database rows. No model sees it, so none can misstate it, and personal data is not
sent to a provider (see ADR 0011).
"""

from __future__ import annotations

import datetime
from zoneinfo import ZoneInfo

from sahana_api.graph.context import StructuredTable
from sahana_api.graph.schemas import Route
from sahana_api.graph.tools import ToolRequest, ToolResult
from sahana_api.logging import get_logger
from sahana_api.memory.recall import SessionProvider
from sahana_api.models.appointment import Appointment
from sahana_api.repositories.appointments import AppointmentRepository
from sahana_api.repositories.patients import PatientRepository
from sahana_api.tools.prompts import RECORDS_UNAVAILABLE, SIGN_IN_REQUIRED
from sahana_api.translations import appointment_sentence

_logger = get_logger("sahana_api.tools.crm")

_COLUMNS = ["Patient ID", "Name", "Status", "Next Appt"]


def _clock(value: datetime.datetime) -> str:
    return value.strftime("%I:%M %p").lstrip("0")


def _cell(appointment: Appointment | None, zone: ZoneInfo) -> str:
    if appointment is None:
        return "None scheduled"
    when = appointment.scheduled_for.astimezone(zone)
    return f"{appointment.department}, {when.day} {when.strftime('%b %Y')}, {_clock(when)}"


class CrmTool:
    """Builds the record reply for the signed-in patient only."""

    route = Route.CRM

    def __init__(self, session_provider: SessionProvider | None, zone: ZoneInfo) -> None:
        self._session_provider = session_provider
        self._zone = zone

    async def run(self, request: ToolRequest) -> ToolResult:
        if self._session_provider is None:
            _logger.warning("crm.unavailable", reason="database_not_configured")
            return ToolResult(
                route=Route.CRM, payload=RECORDS_UNAVAILABLE, metadata={"status": "unavailable"}
            )
        patient_id = request.context.patient_id
        now = datetime.datetime.now(datetime.UTC)
        patient = None
        appointment = None
        if patient_id is not None:
            async with self._session_provider() as session:
                patient = await PatientRepository(session).get_by_id(patient_id)
                appointment = await AppointmentRepository(session).next_upcoming_for_patient(
                    patient_id, now=now
                )
        if patient is None:
            return ToolResult(
                route=Route.CRM, payload=SIGN_IN_REQUIRED, metadata={"status": "sign_in_required"}
            )

        table = StructuredTable(
            columns=list(_COLUMNS),
            rows=[
                [
                    patient.mrn,
                    patient.full_name,
                    patient.status.value.capitalize(),
                    _cell(appointment, self._zone),
                ]
            ],
        )
        return ToolResult(
            route=Route.CRM,
            payload=appointment_sentence(
                appointment.department if appointment is not None else None,
                (appointment.scheduled_for if appointment is not None else now).astimezone(
                    self._zone
                ),
                now.astimezone(self._zone).date(),
                request.language,
            ),
            structured=table,
            metadata={"status": "record"},
        )
