"""Schedule status merge + badge recompute (Nest snapshot resilience)."""
from __future__ import annotations

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.linq360.dashboard.config.dashboard_service import DashboardService
from src.app.linq360.glance_shapes import counts_from_schedule, merge_todays_schedule
from src.app.linq360.models.dashboard import WorkspaceDoctorDashboard


def _item(
    appointment_id: str,
    *,
    status: str,
    appointment_type: str = "REQUEST",
) -> dict:
    return {
        "appointment_id": appointment_id,
        "patient_meta_code": f"PAT-{appointment_id}",
        "appointment_type": appointment_type,
        "patient_name": f"Patient {appointment_id}",
        "first_name": "Patient",
        "last_name": appointment_id,
        "consultation_type": "in-person",
        "time_slot": "10:00 AM",
        "patient_queue_status": status,
    }


def test_merge_does_not_demote_scheduled_to_requested() -> None:
    existing = [_item("1", status="SCHEDULED")]
    incoming = [
        _item("1", status="REQUESTED"),
        _item("2", status="REQUESTED"),
    ]
    merged = merge_todays_schedule(existing, incoming)
    assert merged[0]["patient_queue_status"] == "SCHEDULED"
    assert merged[1]["patient_queue_status"] == "REQUESTED"
    assert counts_from_schedule(merged) == (1, 1)


def test_merge_allows_nest_to_set_cancelled() -> None:
    existing = [_item("1", status="SCHEDULED")]
    incoming = [_item("1", status="CANCELLED")]
    merged = merge_todays_schedule(existing, incoming)
    assert merged[0]["patient_queue_status"] == "CANCELLED"
    assert counts_from_schedule(merged) == (0, 0)


def test_counts_from_schedule_ignores_completed() -> None:
    schedule = [
        _item("1", status="COMPLETED"),
        _item("2", status="REQUESTED"),
        _item("3", status="CHECK_IN"),
    ]
    assert counts_from_schedule(schedule) == (1, 1)


@pytest.mark.asyncio
async def test_full_snapshot_preserves_scheduled_and_recomputes_badges(
    db_session: AsyncSession,
) -> None:
    svc = DashboardService(db_session)
    await svc.upsert_workspace_schedule(
        ph_user_id=5,
        workspace_id=186,
        ws_user_id=329,
        todays_schedule=[_item("1", status="REQUESTED")],
    )
    await svc.upsert_patient_queue_status(
        ph_user_id=5,
        ws_user_id=329,
        workspace_id=186,
        appointment_id="1",
        patient_queue_status="SCHEDULED",
    )

    # Nest sends wrong body counts + demotes A to REQUESTED while adding B.
    glance = await svc.process_dashboard_webhook(
        ph_user_id=5,
        ws_user_id=329,
        workspace_id=186,
        event_type="request.created",
        appointments=0,
        requests=99,
        todays_schedule=[
            _item("1", status="REQUESTED"),
            _item("2", status="REQUESTED"),
        ],
    )
    assert glance["appointments"] == 1
    assert glance["requests"] == 1
    by_id = {i["appointment_id"]: i for i in glance["todays_schedule"]}
    assert by_id["1"]["patient_queue_status"] == "SCHEDULED"
    assert by_id["2"]["patient_queue_status"] == "REQUESTED"

    glance2 = await svc.upsert_patient_queue_status(
        ph_user_id=5,
        ws_user_id=329,
        workspace_id=186,
        appointment_id="2",
        patient_queue_status="SCHEDULED",
    )
    assert glance2["appointments"] == 2
    assert glance2["requests"] == 0

    row = (
        await db_session.execute(
            select(WorkspaceDoctorDashboard).where(
                WorkspaceDoctorDashboard.ph_user_id == 5,
                WorkspaceDoctorDashboard.workspace_id == 186,
                WorkspaceDoctorDashboard.ws_user_id == 329,
            )
        )
    ).scalar_one()
    assert row.appointments == {"count": 2}
    assert row.requests == {"count": 0}
