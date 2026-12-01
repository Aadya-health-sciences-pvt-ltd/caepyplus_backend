"""Dashboard row PK ``id`` + audit columns on ensure."""
from __future__ import annotations

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.linq360.dashboard.dashboard_repository import DashboardRepository
from src.app.linq360.models.dashboard import DoctorDashboard, WorkspaceDoctorDashboard


@pytest.mark.asyncio
async def test_ensure_workspace_dashboard_sets_id_and_audit(
    db_session: AsyncSession,
) -> None:
    repo = DashboardRepository(db_session)
    row = await repo.ensure_workspace_dashboard(
        "5",
        workspace_id=186,
        ws_user_id=329,
    )
    await db_session.flush()

    assert isinstance(row.id, int)
    assert row.id > 0
    assert row.created_by == 329
    assert row.updated_by == 329
    assert row.created_at is not None

    again = await repo.ensure_workspace_dashboard(
        "5",
        workspace_id=186,
        ws_user_id=329,
    )
    assert again.id == row.id
    assert again.updated_by == 329


@pytest.mark.asyncio
async def test_ensure_doctor_dashboard_sets_audit(
    db_session: AsyncSession,
) -> None:
    repo = DashboardRepository(db_session)
    row = await repo.ensure_doctor_dashboard("5", ws_user_id=329)
    await db_session.flush()

    loaded = (
        await db_session.execute(
            select(DoctorDashboard).where(DoctorDashboard.ph_user_id == 5)
        )
    ).scalar_one()
    assert loaded.id == row.id
    assert loaded.created_by == 329
    assert loaded.updated_by == 329
    assert loaded.created_at is not None


@pytest.mark.asyncio
async def test_workspace_dashboard_model_pk_is_id(
    db_session: AsyncSession,
) -> None:
    repo = DashboardRepository(db_session)
    row = await repo.ensure_workspace_dashboard(
        "7",
        workspace_id=1,
        ws_user_id=2,
    )
    await db_session.flush()
    loaded = (
        await db_session.execute(
            select(WorkspaceDoctorDashboard).where(WorkspaceDoctorDashboard.id == row.id)
        )
    ).scalar_one()
    assert loaded.id == row.id
    assert loaded.ph_user_id == 7
    assert "id" in WorkspaceDoctorDashboard.__table__.c
    assert "appointment_id" not in WorkspaceDoctorDashboard.__table__.c
