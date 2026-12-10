"""Structured persistent logs for collection jobs, sources, and keywords."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from sqlalchemy import DateTime, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.database.base import BIGINT_PK, JSON_TYPE, Base, utcnow


class CollectionLog(Base):
    """Stores structured audit & diagnostic events emitted during crawler execution."""

    __tablename__ = "collection_logs"
    __table_args__ = (
        Index("ix_collection_logs_job_timestamp", "job_id", "timestamp"),
        Index("ix_collection_logs_source_level", "source_code", "level"),
    )

    id: Mapped[int] = mapped_column(BIGINT_PK, primary_key=True, autoincrement=True)
    job_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey("collection_jobs.job_id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    source_code: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    keyword_id: Mapped[Optional[int]] = mapped_column(BIGINT_PK, nullable=True, index=True)
    level: Mapped[str] = mapped_column(String(16), nullable=False, default="INFO", index=True)
    event: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    details: Mapped[dict[str, Any]] = mapped_column(JSON_TYPE, nullable=False, default=dict)
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, index=True
    )
