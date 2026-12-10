"""Lightweight persistent async scheduler for recurring keyword-level collections."""

from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.app.core.exceptions import DomainError, JobConflictError
from backend.app.core.logging import get_logger
from backend.app.crawler.scheduler.worker import CrawlerWorkerManager
from backend.app.database.base import utcnow
from backend.app.repositories.keyword_repo import KeywordRepository

logger = get_logger(__name__)


class KeywordAutoScheduler:
    """Evaluates per-keyword recurring schedules in PostgreSQL and launches non-overlapping jobs."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        worker: CrawlerWorkerManager,
        *,
        tick_interval_sec: float = 30.0,
    ) -> None:
        self._session_factory = session_factory
        self._worker = worker
        self._tick_interval_sec = max(0.05, float(tick_interval_sec))
        self._keyword_repo = KeywordRepository()

        self._stop_event = asyncio.Event()
        self._task: Optional[asyncio.Task] = None
        self._last_tick_at: Optional[datetime] = None

    @property
    def is_running(self) -> bool:
        return self._task is not None and not self._task.done()

    @property
    def last_tick_at(self) -> Optional[datetime]:
        return self._last_tick_at

    def start(self) -> None:
        if self.is_running:
            return
        self._stop_event.clear()
        self._task = asyncio.create_task(self._loop(), name="keyword-auto-scheduler")
        logger.info("keyword_scheduler_started", tick_interval_sec=self._tick_interval_sec)

    async def stop(self) -> None:
        self._stop_event.set()
        if self._task is not None:
            try:
                await asyncio.wait_for(self._task, timeout=5.0)
            except asyncio.TimeoutError:
                self._task.cancel()
                try:
                    await self._task
                except asyncio.CancelledError:
                    pass
            finally:
                self._task = None
        logger.info("keyword_scheduler_stopped")

    async def _loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                await self.tick()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.exception("keyword_scheduler_tick_error", error=str(exc))

            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=self._tick_interval_sec)
            except asyncio.TimeoutError:
                continue

    async def tick(
        self,
        *,
        now_utc: Optional[datetime] = None,
        enforce_min_delay: bool = True,
        request_delay_sec: Optional[float] = None,
    ) -> list[str]:
        """Inspect due scheduled keywords and launch independent collection jobs."""
        now = now_utc or utcnow()
        self._last_tick_at = now
        launched_job_ids: list[str] = []

        async with self._session_factory() as session:
            due_keywords = await self._keyword_repo.list_due_scheduled(session, now=now)

        for kw in due_keywords:
            if self._worker.is_keyword_active(kw.id):
                continue
            try:
                preferred = list(kw.preferred_sources or [])
                job_id = await self._worker.start_job(
                    keyword_ids=[kw.id],
                    source_ids=preferred if preferred else None,
                    all_enabled_sources=not bool(preferred),
                    cities=list(kw.cities or []),
                    max_pages=kw.max_pages,
                    request_delay_sec=request_delay_sec,
                    name=f"Scheduled: {kw.original_keyword}",
                    trigger_type="scheduled",
                    enforce_min_delay=enforce_min_delay,
                )
                launched_job_ids.append(job_id)
                logger.info(
                    "scheduled_keyword_job_launched",
                    keyword_id=kw.id,
                    keyword=kw.original_keyword,
                    job_id=job_id,
                )
            except (JobConflictError, DomainError) as exc:
                logger.warning(
                    "scheduled_keyword_skipped",
                    keyword_id=kw.id,
                    reason=str(exc),
                )
        return launched_job_ids
