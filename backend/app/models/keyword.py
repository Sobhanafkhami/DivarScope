"""ORM model for user-defined search keywords and recurring schedule settings."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.database.base import BIGINT_PK, JSON_TYPE, Base, utcnow


class Keyword(Base):
    """Stores original & normalized user keywords, matching config, schedules, and stats."""

    __tablename__ = "keywords"

    id: Mapped[int] = mapped_column(BIGINT_PK, primary_key=True, autoincrement=True)
    original_keyword: Mapped[str] = mapped_column(String(255), nullable=False)
    normalized_keyword: Mapped[str] = mapped_column(
        String(255), unique=True, nullable=False, index=True
    )
    match_mode: Mapped[str] = mapped_column(
        String(32), nullable=False, default="partial"
    )  # exact | partial | multi_token
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)

    # Recurring collection schedule per keyword
    schedule_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    schedule_interval_minutes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    next_run_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    last_run_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_success_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_status: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Keyword-level collection statistics & defaults
    discovered_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    saved_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    preferred_sources: Mapped[list[str]] = mapped_column(JSON_TYPE, nullable=False, default=list)
    cities: Mapped[list[str]] = mapped_column(JSON_TYPE, nullable=False, default=list)
    max_pages: Mapped[int] = mapped_column(Integer, nullable=False, default=5)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )
