"""Drop Nest appointment_id column from workspace_doctor_dashboard.

Revision ID: 028
Revises: 027
Create Date: 2026-12-01

Nest appointment ids remain only in appointment_json.todays_schedule[].
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "028"
down_revision: Union[str, None] = "027"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_SCHEMA = "linq360"
_TABLE = "workspace_doctor_dashboard"


def upgrade() -> None:
    op.drop_column(_TABLE, "appointment_id", schema=_SCHEMA)


def downgrade() -> None:
    op.add_column(
        _TABLE,
        sa.Column("appointment_id", sa.String(length=255), nullable=True),
        schema=_SCHEMA,
    )
