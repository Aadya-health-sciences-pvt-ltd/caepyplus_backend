"""Add Nest appointment_id column after requests on workspace dashboard.

Revision ID: 027
Revises: 026
Create Date: 2026-12-01

Stores the Nest schedule ``appointment_id`` (also kept in appointment_json).
Column order: … requests, appointment_id, appointment_json, audit…
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "027"
down_revision: Union[str, None] = "026"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_SCHEMA = "linq360"
_TABLE = "workspace_doctor_dashboard"
_FQ = f"{_SCHEMA}.{_TABLE}"


def upgrade() -> None:
    op.execute(
        f"""
        CREATE TABLE {_FQ}__new (
            id SERIAL PRIMARY KEY,
            ph_user_id INTEGER NOT NULL,
            ws_user_id INTEGER,
            workspace_id INTEGER NOT NULL,
            appointments JSONB NOT NULL DEFAULT '{{}}'::jsonb,
            requests JSONB NOT NULL DEFAULT '{{}}'::jsonb,
            appointment_id VARCHAR(255),
            appointment_json JSONB NOT NULL DEFAULT '{{"todays_schedule": []}}'::jsonb,
            created_by INTEGER,
            updated_by INTEGER,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ
        )
        """
    )
    op.execute(
        f"""
        INSERT INTO {_FQ}__new (
            id, ph_user_id, ws_user_id, workspace_id,
            appointments, requests, appointment_id, appointment_json,
            created_by, updated_by, created_at, updated_at
        )
        SELECT
            id, ph_user_id, ws_user_id, workspace_id,
            appointments, requests,
            (
                SELECT elem ->> 'appointment_id'
                FROM jsonb_array_elements(
                    COALESCE(appointment_json -> 'todays_schedule', '[]'::jsonb)
                ) WITH ORDINALITY AS t(elem, ord)
                WHERE elem ->> 'appointment_id' IS NOT NULL
                  AND btrim(elem ->> 'appointment_id') <> ''
                ORDER BY ord DESC
                LIMIT 1
            ),
            appointment_json,
            created_by, updated_by, created_at, updated_at
        FROM {_FQ}
        """
    )
    op.execute(f"DROP TABLE {_FQ}")
    op.execute(f"ALTER TABLE {_FQ}__new RENAME TO {_TABLE}")
    op.execute(
        f"""
        CREATE UNIQUE INDEX uq_workspace_doctor_dashboard_ws_ph_workspace
        ON {_FQ} (ws_user_id, ph_user_id, workspace_id)
        """
    )
    op.execute(
        f"""
        CREATE INDEX ix_linq360_workspace_doctor_dashboard_ph_user_id
        ON {_FQ} (ph_user_id)
        """
    )
    op.execute(
        f"""
        CREATE INDEX ix_linq360_workspace_doctor_dashboard_ws_user_id
        ON {_FQ} (ws_user_id)
        """
    )
    op.execute(
        f"""
        CREATE INDEX ix_linq360_workspace_doctor_dashboard_workspace_id
        ON {_FQ} (workspace_id)
        """
    )
    op.execute(
        f"""
        SELECT setval(
            pg_get_serial_sequence('{_FQ}', 'id'),
            COALESCE((SELECT MAX(id) FROM {_FQ}), 1),
            true
        )
        """
    )


def downgrade() -> None:
    op.drop_column(_TABLE, "appointment_id", schema=_SCHEMA)
