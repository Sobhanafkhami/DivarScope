"""Repository for collection jobs, per-(keyword, source) tasks, and structured logs."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.database.base import utcnow
from backend.app.models.collection_job import CollectionJob, CollectionJobKeyword
from backend.app.models.collection_log import CollectionLog


class JobRepository:
    """Manages persistence of collection jobs, keyword/source task slices, and logs."""

    async def create_job(
        self,
        session: AsyncSession,
        *,
        job_id: str,
        source_ids: list[str],
        keyword_ids: list[int],
        config_json: dict[str, Any],
        name: Optional[str] = None,
        trigger_type: str = "manual",
    ) -> CollectionJob:
        now = utcnow()
        job = CollectionJob(
            job_id=job_id,
            name=name,
            trigger_type=trigger_type,
            status="running",
            source_ids=list(source_ids),
            config_json=dict(config_json),
            started_at=now,
            created_at=now,
        )
        session.add(job)
        await session.flush()

        for src_code in source_ids:
            for kw_id in keyword_ids:
                session.add(
                    CollectionJobKeyword(
                        job_id=job_id,
                        keyword_id=kw_id,
                        source_code=src_code,
                        status="pending",
                    )
                )

        await session.commit()
        return await self.get_job(session, job_id) or job

    async def get_job(self, session: AsyncSession, job_id: str) -> Optional[CollectionJob]:
        stmt = (
            select(CollectionJob)
            .options(selectinload(CollectionJob.keyword_tasks))
            .where(CollectionJob.job_id == job_id)
        )
        result = await session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_jobs(
        self,
        session: AsyncSession,
        *,
        status: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[CollectionJob]:
        stmt = select(CollectionJob).options(selectinload(CollectionJob.keyword_tasks))
        if status:
            stmt = stmt.where(CollectionJob.status == status)
        stmt = stmt.order_by(CollectionJob.started_at.desc()).offset(offset).limit(limit)
        result = await session.execute(stmt)
        return list(result.scalars().all())

    async def set_job_status(
        self,
        session: AsyncSession,
        job_id: str,
        status: str,
        stop_reason: Optional[str] = None,
        *,
        finished: bool = False,
    ) -> None:
        job = await self.get_job(session, job_id)
        if job is None:
            return
        job.status = status
        if stop_reason is not None:
            job.stop_reason = stop_reason
        if finished:
            job.finished_at = utcnow()
            if status in {"completed", "partial_success"}:
                job.progress_percent = 100.0
        await session.commit()

    async def update_job_progress(
        self,
        session: AsyncSession,
        job_id: str,
        *,
        status: Optional[str] = None,
        stop_reason: Optional[str] = None,
        pages_processed: Optional[int] = None,
        listings_discovered: Optional[int] = None,
        listings_saved: Optional[int] = None,
        listings_updated: Optional[int] = None,
        duplicates_count: Optional[int] = None,
        error_count: Optional[int] = None,
        progress_percent: Optional[float] = None,
        active_source: Optional[str] = None,
        active_keyword: Optional[str] = None,
        last_request_status: Optional[str] = None,
        last_successful_request_at: Optional[datetime] = None,
        finished: bool = False,
    ) -> None:
        job = await self.get_job(session, job_id)
        if job is None:
            return
        if status is not None:
            job.status = status
        if stop_reason is not None:
            job.stop_reason = stop_reason
        if pages_processed is not None:
            job.pages_processed = pages_processed
        if listings_discovered is not None:
            job.listings_discovered = listings_discovered
        if listings_saved is not None:
            job.listings_saved = listings_saved
        if listings_updated is not None:
            job.listings_updated = listings_updated
        if duplicates_count is not None:
            job.duplicates_count = duplicates_count
        if error_count is not None:
            job.error_count = error_count
        if progress_percent is not None:
            job.progress_percent = round(max(0.0, min(100.0, float(progress_percent))), 2)
        if active_source is not None:
            job.active_source = active_source
        if active_keyword is not None:
            job.active_keyword = active_keyword
        if last_request_status is not None:
            job.last_request_status = last_request_status
        if last_successful_request_at is not None:
            job.last_successful_request_at = last_successful_request_at
        if finished:
            job.finished_at = utcnow()
            job.active_source = None
            job.active_keyword = None
        await session.commit()

    async def update_task_progress(
        self,
        session: AsyncSession,
        *,
        job_id: str,
        keyword_id: int,
        source_code: str,
        status: Optional[str] = None,
        stop_reason: Optional[str] = None,
        pages_processed: Optional[int] = None,
        listings_discovered: Optional[int] = None,
        listings_saved: Optional[int] = None,
        listings_updated: Optional[int] = None,
        duplicates_count: Optional[int] = None,
        error_count: Optional[int] = None,
        started: bool = False,
        finished: bool = False,
    ) -> None:
        stmt = select(CollectionJobKeyword).where(
            CollectionJobKeyword.job_id == job_id,
            CollectionJobKeyword.keyword_id == keyword_id,
            CollectionJobKeyword.source_code == source_code,
        )
        task = (await session.execute(stmt)).scalar_one_or_none()
        if task is None:
            return
        if status is not None:
            task.status = status
        if stop_reason is not None:
            task.stop_reason = stop_reason
        if pages_processed is not None:
            task.pages_processed = pages_processed
        if listings_discovered is not None:
            task.listings_discovered = listings_discovered
        if listings_saved is not None:
            task.listings_saved = listings_saved
        if listings_updated is not None:
            task.listings_updated = listings_updated
        if duplicates_count is not None:
            task.duplicates_count = duplicates_count
        if error_count is not None:
            task.error_count = error_count
        if started and task.started_at is None:
            task.started_at = utcnow()
        if finished:
            task.finished_at = utcnow()
        await session.commit()

    async def add_log(
        self,
        session: AsyncSession,
        *,
        job_id: Optional[str],
        level: str,
        event: str,
        message: str,
        source_code: Optional[str] = None,
        keyword_id: Optional[int] = None,
        details: Optional[dict[str, Any]] = None,
    ) -> CollectionLog:
        entry = CollectionLog(
            job_id=job_id,
            source_code=source_code,
            keyword_id=keyword_id,
            level=level.upper(),
            event=event,
            message=message,
            details=dict(details or {}),
            timestamp=utcnow(),
        )
        session.add(entry)
        await session.commit()
        return entry

    async def get_logs(
        self,
        session: AsyncSession,
        *,
        job_id: Optional[str] = None,
        source_code: Optional[str] = None,
        level: Optional[str] = None,
        limit: int = 100,
    ) -> list[CollectionLog]:
        stmt = select(CollectionLog)
        if job_id:
            stmt = stmt.where(CollectionLog.job_id == job_id)
        if source_code:
            stmt = stmt.where(CollectionLog.source_code == source_code)
        if level:
            stmt = stmt.where(CollectionLog.level == level.upper())
        stmt = stmt.order_by(CollectionLog.timestamp.desc(), CollectionLog.id.desc()).limit(limit)
        result = await session.execute(stmt)
        return list(result.scalars().all())
