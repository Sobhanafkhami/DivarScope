"""Crawler execution control (start, pause, resume, stop, status) and recurring scheduler endpoints."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Body, Depends, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.deps import get_auto_scheduler, get_worker_manager
from backend.app.crawler.scheduler.auto_scheduler import KeywordAutoScheduler
from backend.app.crawler.scheduler.worker import CrawlerWorkerManager
from backend.app.database.session import get_db
from backend.app.models.keyword import Keyword
from backend.app.repositories.job_repo import JobRepository
from backend.app.schemas.crawler import (
    CrawlerActionRequest,
    CrawlerStartRequest,
    CrawlerStatusOut,
    SchedulerStatusOut,
)

router = APIRouter(prefix="/crawler", tags=["Crawler"])


async def serialize_job(db: AsyncSession, job) -> dict:
    kw_ids = [t.keyword_id for t in (job.keyword_tasks or [])]
    kw_map: dict[int, str] = {}
    if kw_ids:
        rows = (await db.execute(select(Keyword).where(Keyword.id.in_(kw_ids)))).scalars().all()
        kw_map = {k.id: k.original_keyword for k in rows}

    return {
        "job_id": job.job_id,
        "name": job.name,
        "trigger_type": job.trigger_type,
        "status": job.status,
        "stop_reason": job.stop_reason,
        "source_ids": list(job.source_ids or []),
        "config_json": dict(job.config_json or {}),
        "pages_processed": job.pages_processed,
        "listings_discovered": job.listings_discovered,
        "listings_saved": job.listings_saved,
        "listings_updated": job.listings_updated,
        "duplicates_count": job.duplicates_count,
        "error_count": job.error_count,
        "progress_percent": job.progress_percent,
        "active_source": job.active_source,
        "active_keyword": job.active_keyword,
        "last_request_status": job.last_request_status,
        "last_successful_request_at": job.last_successful_request_at,
        "started_at": job.started_at,
        "finished_at": job.finished_at,
        "tasks": [
            {
                "id": t.id,
                "job_id": t.job_id,
                "keyword_id": t.keyword_id,
                "keyword_text": kw_map.get(t.keyword_id),
                "source_code": t.source_code,
                "status": t.status,
                "stop_reason": t.stop_reason,
                "pages_processed": t.pages_processed,
                "listings_discovered": t.listings_discovered,
                "listings_saved": t.listings_saved,
                "listings_updated": t.listings_updated,
                "duplicates_count": t.duplicates_count,
                "error_count": t.error_count,
                "started_at": t.started_at,
                "finished_at": t.finished_at,
            }
            for t in (job.keyword_tasks or [])
        ],
    }


@router.post("/start", status_code=status.HTTP_202_ACCEPTED)
async def start_crawler(
    payload: CrawlerStartRequest,
    worker: CrawlerWorkerManager = Depends(get_worker_manager),
) -> dict:
    """Launch a non-blocking multi-source keyword collection job immediately."""
    job_id = await worker.start_job(
        keywords=payload.keywords,
        keyword_ids=payload.keyword_ids,
        source_ids=payload.source_ids,
        all_enabled_sources=payload.all_enabled_sources,
        cities=payload.cities,
        max_pages=payload.max_pages,
        limit_per_keyword=payload.limit_per_keyword,
        request_delay_sec=payload.request_delay_sec,
        concurrency=payload.concurrency,
        match_mode=payload.match_mode,
        name=payload.name,
        collect_phone_numbers=payload.collect_phone_numbers,
        max_contact_fetches=payload.max_contact_fetches,
        contact_delay_sec=payload.contact_delay_sec,
    )
    return {
        "job_id": job_id,
        "status": "running",
        "message": "Collection job accepted and started in background.",
    }


@router.post("/pause")
async def pause_crawler(
    payload: Optional[CrawlerActionRequest] = Body(default=None),
    worker: CrawlerWorkerManager = Depends(get_worker_manager),
) -> dict:
    job_id = await worker.pause_job(payload.job_id if payload else None)
    return {"job_id": job_id, "status": "paused", "message": f"Job '{job_id}' paused."}


@router.post("/resume")
async def resume_crawler(
    payload: Optional[CrawlerActionRequest] = Body(default=None),
    worker: CrawlerWorkerManager = Depends(get_worker_manager),
) -> dict:
    job_id = await worker.resume_job(payload.job_id if payload else None)
    return {"job_id": job_id, "status": "running", "message": f"Job '{job_id}' resumed."}


@router.post("/stop")
async def stop_crawler(
    payload: Optional[CrawlerActionRequest] = Body(default=None),
    worker: CrawlerWorkerManager = Depends(get_worker_manager),
) -> dict:
    job_id = await worker.stop_job(payload.job_id if payload else None)
    return {"job_id": job_id, "status": "stopping", "message": f"Stop signal sent to '{job_id}'."}


@router.get("/status", response_model=CrawlerStatusOut)
async def get_crawler_status(
    db: AsyncSession = Depends(get_db),
    worker: CrawlerWorkerManager = Depends(get_worker_manager),
    scheduler: KeywordAutoScheduler = Depends(get_auto_scheduler),
) -> dict:
    job_repo = JobRepository()
    active_ids = worker.active_job_ids
    active_jobs = []
    for jid in active_ids:
        row = await job_repo.get_job(db, jid)
        if row is not None:
            active_jobs.append(await serialize_job(db, row))

    recent_jobs = await job_repo.list_jobs(db, limit=1)
    latest_job = await serialize_job(db, recent_jobs[0]) if recent_jobs else None

    target_log_job_id = active_ids[-1] if active_ids else (recent_jobs[0].job_id if recent_jobs else None)
    logs = await job_repo.get_logs(db, job_id=target_log_job_id, limit=100)

    sched_count = int(
        (
            await db.execute(
                select(func.count(Keyword.id)).where(
                    Keyword.is_enabled.is_(True),
                    Keyword.schedule_enabled.is_(True),
                )
            )
        ).scalar_one()
        or 0
    )

    return {
        "is_running": worker.is_running,
        "worker_state": worker.get_worker_state(),
        "active_job_ids": active_ids,
        "active_jobs": active_jobs,
        "latest_job": latest_job,
        "scheduler": {
            "is_running": scheduler.is_running,
            "last_tick_at": scheduler.last_tick_at,
            "scheduled_keywords_count": sched_count,
        },
        "recent_logs": logs,
    }


@router.get("/scheduler", response_model=SchedulerStatusOut)
async def get_scheduler_status(
    db: AsyncSession = Depends(get_db),
    scheduler: KeywordAutoScheduler = Depends(get_auto_scheduler),
) -> dict:
    sched_count = int(
        (
            await db.execute(
                select(func.count(Keyword.id)).where(
                    Keyword.is_enabled.is_(True),
                    Keyword.schedule_enabled.is_(True),
                )
            )
        ).scalar_one()
        or 0
    )
    return {
        "is_running": scheduler.is_running,
        "last_tick_at": scheduler.last_tick_at,
        "scheduled_keywords_count": sched_count,
    }


@router.post("/scheduler/start", response_model=SchedulerStatusOut)
async def start_scheduler(
    db: AsyncSession = Depends(get_db),
    scheduler: KeywordAutoScheduler = Depends(get_auto_scheduler),
) -> dict:
    scheduler.start()
    return await get_scheduler_status(db=db, scheduler=scheduler)


@router.post("/scheduler/stop", response_model=SchedulerStatusOut)
async def stop_scheduler(
    db: AsyncSession = Depends(get_db),
    scheduler: KeywordAutoScheduler = Depends(get_auto_scheduler),
) -> dict:
    await scheduler.stop()
    return await get_scheduler_status(db=db, scheduler=scheduler)
