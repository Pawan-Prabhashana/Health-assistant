"""The signed-in patient's own endpoints."""

from __future__ import annotations

import datetime
import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from sahana_api.repositories.appointments import AppointmentRepository
from tests.support import new_phone, sign_in

pytestmark = pytest.mark.pg


async def test_phone_is_normalized(pg_client: AsyncClient) -> None:
    national = "0" + new_phone().removeprefix("+94")
    patient = await sign_in(pg_client, national, "Nimal")
    assert patient["phone"] == "+94" + national[1:]


async def test_invalid_phone_is_rejected_without_echoing_it(pg_client: AsyncClient) -> None:
    response = await pg_client.post("/auth/code", json={"phone": "12345-not-a-phone"})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert response.json()["error"]["fields"][0]["field"] == "phone"
    assert "12345" not in response.text


async def test_rename(pg_client: AsyncClient) -> None:
    await sign_in(pg_client, new_phone(), "Before")
    response = await pg_client.patch("/patients/me", json={"full_name": "  After  "})
    assert response.json()["full_name"] == "After"
    blank = await pg_client.patch("/patients/me", json={"full_name": "   "})
    assert blank.status_code == 422


async def test_appointments_are_the_callers_own(
    pg_client: AsyncClient, db_session: AsyncSession
) -> None:
    other = await sign_in(pg_client, new_phone(), "Other")
    me = await sign_in(pg_client, new_phone(), "Me")
    when = datetime.datetime.now(datetime.UTC) + datetime.timedelta(days=2)
    repo = AppointmentRepository(db_session)
    await repo.add(uuid.UUID(other["id"]), "Secret Ward", when)
    await repo.add(uuid.UUID(me["id"]), "Cardiology", when)

    listed = (await pg_client.get("/patients/me/appointments")).json()
    assert [item["department"] for item in listed] == ["Cardiology"]
