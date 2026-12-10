"""ORM models for collection jobs and per-(keyword, source) execution tasks."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from sqlalchemy import DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database.base import BIGINT_PK, JSON_TYPE, Base, utcnow


class CollectionJob(Base):
    """Parent collection job coordinating one or more keywords across one or more sources."""

    __tablename__ = "collection_jobs"
    __table_args__ = (Index("ix_collection_jobs_status_started", "status", "started_at"),)

    id: Mapped[int] = mapped_column(BIGINT_PK, primary_key=True, autoincrement=True)
    job_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    trigger_type: Mapped[str] = mapped_column(
        String(32), nullable=False, default="manual"
    )  # manual | scheduled
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="pending", index=True
    )  # pending | running | paused | completed | partial_success | stopped | stopped_restricted | failed
    stop_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    source_ids: Mapped[list[str]] = mapped_column(JSON_TYPE, nullable=False, default=list)
    config_json: Mapped[dict[str, Any]] = mapped_column(JSON_TYPE, nullable=False, default=dict)

    pages_processed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    listings_discovered: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    listings_saved: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    listings_updated: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duplicates_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    progress_percent: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)

    active_source: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    active_keyword: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    last_request_status: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    last_successful_request_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, index=True
    )
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    keyword_tasks: Mapped[list["CollectionJobKeyword"]] = relationship(
        "CollectionJobKeyword",
        back_populates="job",
        cascade="all, delete-orphan",
    )


class CollectionJobKeyword(Base):
    """Associates each (keyword, source) slice inside a parent CollectionJob for isolated progress."""

    __tablename__ = "collection_job_keywords"
    __table_args__ = (
        UniqueConstraint("job_id", "keyword_id", "source_code", name="uq_job_keyword_source"),
        Index("ix_job_keywords_job_status", "job_id", "status"),
    )

    id: Mapped[int] = mapped_column(BIGINT_PK, primary_key=True, autoincrement=True)
    job_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("collection_jobs.job_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    keyword_id: Mapped[int] = mapped_column(
        BIGINT_PK,
        ForeignKey("keywords.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source_code: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("sources.code", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending", index=True)
    stop_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    pages_processed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    listings_discovered: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    listings_saved: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    listings_updated: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duplicates_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    job: Mapped["CollectionJob"] = relationship("CollectionJob", back_populates="keyword_tasks")
