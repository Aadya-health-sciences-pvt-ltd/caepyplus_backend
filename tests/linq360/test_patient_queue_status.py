"""patient_queue_status on schedule items + queue-status webhook patch."""
from __future__ import annotations

import pytest
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.linq360.dashboard.config.dashboard_service import DashboardService
from src.app.linq360.models.dashboard import WorkspaceDoctorDashboard
from src.app.linq360.schemas.dashboard import WorkspaceAppointmentItem
from src.app.linq360.schemas.engagement import QueueStatusWebhookPayload
from src.app.linq360.services.practice_hub_pending_client import PracticeHubPendingError


def _patient(**overrides: object) -> dict:
    base = {
        "appointment_id": "1",
        "patient_meta_code": "PAT-002",
        "appointment_type": "REQUEST",
        "patient_name": "Anita Sharma",
        "first_name": "Anita",
        "last_name": "Sharma",
        "consultation_type": "teleconsultation",
        "time_slot": "11:00 AM",
        "patient_queue_status": "REQUESTED",
    }
    base.update(overrides)
    return base


def test_schedule_item_accepts_patient_queue_status() -> None:
    item = WorkspaceAppointmentItem.model_validate(
        _patient(consultation_name="General Consultation")
    )
    dumped = item.model_dump(mode="json", exclude_none=True)
    assert dumped["patient_queue_status"] == "REQUESTED"
    assert dumped["appointment_id"] == "1"
    assert dumped["consultation_name"] == "General Consultation"


def test_schedule_item_accepts_typo_alias() -> None:
    raw = _patient()
    del raw["patient_queue_status"]
    raw["patien_queue_status"] = "SCHEDULED"
    item = WorkspaceAppointmentItem.model_validate(raw)
    assert item.patient_queue_status == "SCHEDULED"


def test_schedule_item_accepts_paused_value() -> None:
    item = WorkspaceAppointmentItem.model_validate(_patient(patient_queue_status="PAUSE"))
    assert item.model_dump(mode="json")["patient_queue_status"] == "PAUSE"


def test_schedule_item_rejects_unknown_status() -> None:
    with pytest.raises(ValidationError):
        WorkspaceAppointmentItem.model_validate(_patient(patient_queue_status="approved"))


def test_queue_status_payload_minimal() -> None:
    payload = QueueStatusWebhookPayload.model_validate(
        {
            "ph_user_id": 5,
            "ws_user_id": 329,
            "workspace_id": 186,
            "appointment_id": "1",
            "patient_queue_status": "SCHEDULED",
        }
    )
    assert payload.appointment_id == "1"
    assert payload.patient_queue_status.value == "SCHEDULED"


def test_queue_status_payload_typo_alias() -> None:
    payload = QueueStatusWebhookPayload.model_validate(
        {
            "ph_user_id": 5,
            "ws_user_id": 329,
            "workspace_id": 186,
            "appointment_id": 1,
            "patien_queue_status": "CHECK_IN",
        }
    )
    assert payload.appointment_id == "1"
    assert payload.patient_queue_status.value == "CHECK_IN"


@pytest.mark.asyncio
async def test_upsert_patient_queue_status_approve_adjusts_badges(
    db_session: AsyncSession,
) -> None:
    patient = _patient()
    other = _patient(
        appointment_id="2",
        patient_meta_code="PAT-003",
        patient_name="Other",
        first_name="Other",
        last_name="Person",
        patient_queue_status="REQUESTED",
    )
    svc = DashboardService(db_session)
    await svc.upsert_workspace_schedule(
        ph_user_id=5,
        workspace_id=186,
        ws_user_id=329,
        appointments=0,
        requests=2,
        todays_schedule=[patient, other],
    )
    await db_session.flush()

    glance = await svc.upsert_patient_queue_status(
        ph_user_id=5,
        ws_user_id=329,
        workspace_id=186,
        appointment_id="1",
        patient_queue_status="SCHEDULED",
    )
    assert glance["requests"] == 1
    assert glance["appointments"] == 1
    schedule = glance["todays_schedule"]
    assert len(schedule) == 2
    first = next(i for i in schedule if i["appointment_id"] == "1")
    second = next(i for i in schedule if i["appointment_id"] == "2")
    assert first["patient_queue_status"] == "SCHEDULED"
    assert first["patient_name"] == "Anita Sharma"
    assert first["time_slot"] == "11:00 AM"
    assert second["patient_queue_status"] == "REQUESTED"

    row = (
        await db_session.execute(
            select(WorkspaceDoctorDashboard).where(
                WorkspaceDoctorDashboard.ph_user_id == 5,
                WorkspaceDoctorDashboard.workspace_id == 186,
                WorkspaceDoctorDashboard.ws_user_id == 329,
            )
        )
    ).scalar_one()
    assert row.requests == {"count": 1}
    assert row.appointments == {"count": 1}
    stored = row.appointment_json["todays_schedule"]
    assert stored[0]["patient_queue_status"] == "SCHEDULED"
    assert stored[1]["patient_queue_status"] == "REQUESTED"


@pytest.mark.asyncio
async def test_upsert_patient_queue_status_approve_is_idempotent(
    db_session: AsyncSession,
) -> None:
    svc = DashboardService(db_session)
    await svc.upsert_workspace_schedule(
        ph_user_id=5,
        workspace_id=186,
        ws_user_id=329,
        appointments=0,
        requests=1,
        todays_schedule=[_patient()],
    )
    await db_session.flush()

    await svc.upsert_patient_queue_status(
        ph_user_id=5,
        ws_user_id=329,
        workspace_id=186,
        appointment_id="1",
        patient_queue_status="SCHEDULED",
    )
    glance = await svc.upsert_patient_queue_status(
        ph_user_id=5,
        ws_user_id=329,
        workspace_id=186,
        appointment_id="1",
        patient_queue_status="SCHEDULED",
    )
    assert glance["requests"] == 0
    assert glance["appointments"] == 1


@pytest.mark.asyncio
async def test_upsert_patient_queue_status_sets_consultation_name(
    db_session: AsyncSession,
) -> None:
    svc = DashboardService(db_session)
    await svc.upsert_workspace_schedule(
        ph_user_id=5,
        workspace_id=186,
        ws_user_id=329,
        appointments=0,
        requests=1,
        todays_schedule=[_patient()],
    )
    await db_session.flush()

    glance = await svc.upsert_patient_queue_status(
        ph_user_id=5,
        ws_user_id=329,
        workspace_id=186,
        appointment_id="1",
        patient_queue_status="SCHEDULED",
        consultation_name="Follow-up",
    )
    assert glance["todays_schedule"][0]["consultation_name"] == "Follow-up"
    assert glance["todays_schedule"][0]["patient_queue_status"] == "SCHEDULED"


@pytest.mark.asyncio
async def test_upsert_patient_queue_status_cancel_decrements_requests_only(
    db_session: AsyncSession,
) -> None:
    svc = DashboardService(db_session)
    await svc.upsert_workspace_schedule(
        ph_user_id=5,
        workspace_id=186,
        ws_user_id=329,
        appointments=3,
        requests=1,
        todays_schedule=[_patient()],
    )
    await db_session.flush()

    glance = await svc.upsert_patient_queue_status(
        ph_user_id=5,
        ws_user_id=329,
        workspace_id=186,
        appointment_id="1",
        patient_queue_status="CANCELLED",
    )
    assert glance["requests"] == 0
    assert glance["appointments"] == 3
    assert glance["todays_schedule"][0]["patient_queue_status"] == "CANCELLED"


@pytest.mark.asyncio
async def test_upsert_patient_queue_status_404_unknown_id(
    db_session: AsyncSession,
) -> None:
    svc = DashboardService(db_session)
    await svc.upsert_workspace_schedule(
        ph_user_id=5,
        workspace_id=186,
        ws_user_id=329,
        todays_schedule=[_patient()],
    )
    await db_session.flush()

    with pytest.raises(PracticeHubPendingError) as exc:
        await svc.upsert_patient_queue_status(
            ph_user_id=5,
            ws_user_id=329,
            workspace_id=186,
            appointment_id="999",
            patient_queue_status="SCHEDULED",
        )
    assert exc.value.status_code == 404


@pytest.mark.asyncio
async def test_upsert_patient_queue_status_404_missing_row(
    db_session: AsyncSession,
) -> None:
    svc = DashboardService(db_session)
    with pytest.raises(PracticeHubPendingError) as exc:
        await svc.upsert_patient_queue_status(
            ph_user_id=5,
            ws_user_id=329,
            workspace_id=186,
            appointment_id="1",
            patient_queue_status="SCHEDULED",
        )
    assert exc.value.status_code == 404


@pytest.mark.asyncio
async def test_dashboard_webhook_stores_queue_status(
    db_session: AsyncSession,
) -> None:
    patient = _patient()
    svc = DashboardService(db_session)
    glance = await svc.process_dashboard_webhook(
        ph_user_id=5,
        ws_user_id=329,
        workspace_id=186,
        event_type="request.created",
        appointments=0,
        requests=1,
        todays_schedule=[patient],
    )
    assert glance["todays_schedule"][0]["patient_queue_status"] == "REQUESTED"
