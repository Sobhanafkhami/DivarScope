"""Add divar_sessions table and optional contact fields on listings.

Revision ID: 0002_divar_auth_and_contacts
Revises: 0001_initial_universal_schema
Create Date: 2026-12-10 21:05:00
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0002_divar_auth_and_contacts"
down_revision: Union[str, None] = "0001_initial_universal_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

BIGINT_PK = sa.BigInteger().with_variant(sa.Integer(), "sqlite")


def upgrade() -> None:
    op.create_table(
        "divar_sessions",
        sa.Column("id", BIGINT_PK, primary_key=True, autoincrement=True),
        sa.Column("account_label", sa.String(length=64), nullable=False, server_default="default"),
        sa.Column("phone_number", sa.String(length=32), nullable=True),
        sa.Column("auth_token", sa.Text(), nullable=True),
        sa.Column("refresh_token", sa.Text(), nullable=True),
        sa.Column("device_id", sa.String(length=128), nullable=True),
        sa.Column("pre_auth_session_id", sa.String(length=256), nullable=True),
        sa.Column("otp_device_id", sa.String(length=256), nullable=True),
        sa.Column("auth_method", sa.String(length=32), nullable=False, server_default="otp"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="logged_out"),
        sa.Column("status_message", sa.Text(), nullable=True),
        sa.Column("token_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("daily_quota_limit", sa.Integer(), nullable=False, server_default="25"),
        sa.Column("daily_fetches_used", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("quota_reset_date", sa.String(length=16), nullable=True),
        sa.Column("total_fetches", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_fetch_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("account_label", name="uq_divar_sessions_account_label"),
    )
    op.create_index("ix_divar_sessions_account_label", "divar_sessions", ["account_label"], unique=True)

    op.add_column("listings", sa.Column("contact_phone", sa.String(length=32), nullable=True))
    op.add_column("listings", sa.Column("contact_status", sa.String(length=32), nullable=True))
    op.add_column("listings", sa.Column("contact_fetched_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_listings_contact_phone", "listings", ["contact_phone"])


def downgrade() -> None:
    op.drop_index("ix_listings_contact_phone", table_name="listings")
    op.drop_column("listings", "contact_fetched_at")
    op.drop_column("listings", "contact_status")
    op.drop_column("listings", "contact_phone")
    op.drop_table("divar_sessions")
