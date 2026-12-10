"""Raise default daily phone lookup quota in divar_sessions to 200.

Revision ID: 0003_raise_daily_quota_default_to_200
Revises: 0002_divar_auth_and_contacts
Create Date: 2026-12-10 22:22:00
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003_raise_daily_quota_default_to_200"
down_revision: Union[str, None] = "0002_divar_auth_and_contacts"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("divar_sessions") as batch_op:
        batch_op.alter_column(
            "daily_quota_limit",
            existing_type=sa.Integer(),
            nullable=False,
            server_default="200",
        )
    op.execute("UPDATE divar_sessions SET daily_quota_limit = 200 WHERE daily_quota_limit = 25")


def downgrade() -> None:
    op.execute("UPDATE divar_sessions SET daily_quota_limit = 25 WHERE daily_quota_limit = 200")
    with op.batch_alter_table("divar_sessions") as batch_op:
        batch_op.alter_column(
            "daily_quota_limit",
            existing_type=sa.Integer(),
            nullable=False,
            server_default="25",
        )
