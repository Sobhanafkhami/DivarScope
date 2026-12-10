"""Domain-independent data quality reports summarizing validation metrics."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.database.base import BIGINT_PK, JSON_TYPE, Base, utcnow


class DataQualityReport(Base):
    """Persisted validation and completeness summary per job or dataset snapshot."""

    __tablename__ = "data_quality_reports"

    id: Mapped[int] = mapped_column(BIGINT_PK, primary_key=True, autoincrement=True)
    job_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey("collection_jobs.job_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    source_code: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)

    total_records: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    valid_records: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    flagged_records: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    missing_title_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    missing_price_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    missing_location_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    missing_category_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    missing_attributes_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ambiguous_currency_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duplicate_associations_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    average_quality_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    flag_breakdown: Mapped[dict[str, Any]] = mapped_column(JSON_TYPE, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, index=True
    )
