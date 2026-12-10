"""Collection jobs listing, detail inspection, and structured logs endpoints."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.v1.crawler import serialize_job
from backend.app.core.exceptions import ResourceNotFoundError
from backend.app.database.session import get_db
from backend.app.repositories.job_repo import JobRepository
from backend.app.schemas.crawler import CollectionLogOut, JobOut

router = APIRouter(prefix="/jobs", tags=["Jobs"])


@router.get("", response_model=list[JobOut])
async def list_jobs(
    status: Optional[str] = Query(default=None),
    limit: int = Query(default=30, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    repo = JobRepository()
    jobs = await repo.list_jobs(db, status=status, limit=limit, offset=offset)
    return [await serialize_job(db, j) for j in jobs]


@router.get("/{job_id}", response_model=JobOut)
async def get_job(
    job_id: str,
    db: AsyncSession = Depends(get_db),
) -> dict:
    repo = JobRepository()
    job = await repo.get_job(db, job_id)
    if job is None:
        raise ResourceNotFoundError(f"Collection job '{job_id}' not found.")
    return await serialize_job(db, job)


@router.get("/{job_id}/logs", response_model=list[CollectionLogOut])
async def get_job_logs(
    job_id: str,
    level: Optional[str] = Query(default=None),
    source_code: Optional[str] = Query(default=None),
    limit: int = Query(default=200, ge=1, le=1000),
    db: AsyncSession = Depends(get_db),
) -> list:
    repo = JobRepository()
    job = await repo.get_job(db, job_id)
    if job is None:
        raise ResourceNotFoundError(f"Collection job '{job_id}' not found.")
    return await repo.get_logs(db, job_id=job_id, source_code=source_code, level=level, limit=limit)
