"""ORM model for persisted Divar account session and daily contact-fetch safety quota."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.database.base import BIGINT_PK, Base, utcnow


class DivarSession(Base):
    """Stores a user-authenticated Divar session and conservative daily contact lookup quota."""

    __tablename__ = "divar_sessions"

    id: Mapped[int] = mapped_column(BIGINT_PK, primary_key=True, autoincrement=True)
    account_label: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False, default="default", index=True
    )
    phone_number: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    auth_token: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    refresh_token: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    device_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    pre_auth_session_id: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)
    otp_device_id: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)
    auth_method: Mapped[str] = mapped_column(String(32), nullable=False, default="otp")

    # logged_out | pending_otp | authenticated | expired | rate_limited
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="logged_out")
    status_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    token_expires_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    daily_quota_limit: Mapped[int] = mapped_column(Integer, nullable=False, default=200)
    daily_fetches_used: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    quota_reset_date: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    total_fetches: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    last_verified_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_fetch_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )
