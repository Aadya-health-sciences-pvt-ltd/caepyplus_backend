"""Rename workspace dashboard PK; add audit columns to both dashboards.

Revision ID: 026
Revises: 025
Create Date: 2026-12-01

- ``workspace_doctor_dashboard.appointment_id`` → ``id``
- Add ``created_by``, ``updated_by``, ``created_at``, ``updated_at``
  to ``workspace_doctor_dashboard`` and ``doctor_dashboard``
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "026"
down_revision: Union[str, None] = "025"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_SCHEMA = "linq360"
_WS = "workspace_doctor_dashboard"
_DOC = "doctor_dashboard"


def upgrade() -> None:
    op.alter_column(
        _WS,
        "appointment_id",
        new_column_name="id",
        schema=_SCHEMA,
    )

    for table in (_WS, _DOC):
        op.add_column(
            table,
            sa.Column("created_by", sa.Integer(), nullable=True),
            schema=_SCHEMA,
        )
        op.add_column(
            table,
            sa.Column("updated_by", sa.Integer(), nullable=True),
            schema=_SCHEMA,
        )
        op.add_column(
            table,
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
                nullable=False,
            ),
            schema=_SCHEMA,
        )
        op.add_column(
            table,
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
            schema=_SCHEMA,
        )


def downgrade() -> None:
    for table in (_WS, _DOC):
        op.drop_column(table, "updated_at", schema=_SCHEMA)
        op.drop_column(table, "created_at", schema=_SCHEMA)
        op.drop_column(table, "updated_by", schema=_SCHEMA)
        op.drop_column(table, "created_by", schema=_SCHEMA)

    op.alter_column(
        _WS,
        "id",
        new_column_name="appointment_id",
        schema=_SCHEMA,
    )
