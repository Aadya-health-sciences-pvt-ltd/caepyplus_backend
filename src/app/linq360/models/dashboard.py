"""Linq360 dashboard models (schema ``linq360``)."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, Integer, JSON, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from ...db.session import Base
from ..glance_shapes import empty_todays_schedule


class WorkspaceDoctorDashboard(Base):
    """Workspace-level doctor dashboard row (schema ``linq360``).

    One row per ``(ws_user_id, ph_user_id, workspace_id)``.

    Same portal user + doctor + workspace → upsert.
    Same portal user + doctor + different workspace → new row
    (a doctor can work in multiple workspaces).

    Column order:
    id, ph_user_id, ws_user_id, workspace_id,
    appointments, requests, appointment_json,
    created_by, updated_by, created_at, updated_at

    ``appointment_json`` shape: ``{ "todays_schedule": [ ...patient objects ] }``.
    Nest appointment ids live in ``todays_schedule[].appointment_id``.
    Pending content lives on ``DoctorDashboard.todays_glance``, not here.
    """

    __tablename__ = "workspace_doctor_dashboard"
    __table_args__ = (
        UniqueConstraint(
            "ws_user_id",
            "ph_user_id",
            "workspace_id",
            name="uq_workspace_doctor_dashboard_ws_ph_workspace",
        ),
        {"schema": "linq360"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ph_user_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    ws_user_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    workspace_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    appointments: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    requests: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    appointment_json: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        nullable=False,
        default=empty_todays_schedule,
    )
    created_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
    updated_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        onupdate=func.now(),
        nullable=True,
    )


class DoctorDashboard(Base):
    """Doctor-level dashboard (schema ``linq360``).

    Holds Today-at-a-Glance **pending content** only (reviews / blog / podcast).
    """

    __tablename__ = "doctor_dashboard"
    __table_args__ = {"schema": "linq360"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ph_user_id: Mapped[int | None] = mapped_column(Integer, nullable=True, unique=True, index=True)
    ws_user_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    todays_glance: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        nullable=False,
        default=dict,
    )
    created_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
    updated_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        onupdate=func.now(),
        nullable=True,
    )
