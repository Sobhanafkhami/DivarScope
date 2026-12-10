"""Statistics, keyword/category analytics, and data quality endpoints."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.deps import get_worker_manager
from backend.app.crawler.scheduler.worker import CrawlerWorkerManager
from backend.app.database.session import get_db
from backend.app.repositories.listing_repo import ListingRepository
from backend.app.repositories.quality_repo import QualityRepository
from backend.app.schemas.statistics import (
    CategoryStatOut,
    DashboardStatsOut,
    DataQualityOverviewOut,
    KeywordStatOut,
)
from backend.app.services.statistics_service import StatisticsService

router = APIRouter(tags=["Statistics & Quality"])


@router.get("/statistics", response_model=DashboardStatsOut)
async def get_statistics(
    db: AsyncSession = Depends(get_db),
    worker: CrawlerWorkerManager = Depends(get_worker_manager),
) -> dict:
    service = StatisticsService()
    return await service.get_dashboard_statistics(db, worker_state=worker.get_worker_state())


@router.get("/statistics/keywords", response_model=list[KeywordStatOut])
async def get_keyword_statistics(
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    service = StatisticsService()
    return await service.get_keyword_statistics(db)


@router.get("/statistics/categories", response_model=list[CategoryStatOut])
async def get_category_statistics(
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    service = StatisticsService()
    return await service.get_category_statistics(db)


@router.get("/quality", response_model=DataQualityOverviewOut)
async def get_data_quality_overview(
    quality_flag: Optional[str] = Query(default=None),
    source_code: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
) -> dict:
    qual_repo = QualityRepository()
    listing_repo = ListingRepository()
    live_summary = await qual_repo.compute_live_summary(db, source_code=source_code)
    recent_reports = await qual_repo.list_reports(db, limit=15)

    if quality_flag:
        flagged_rows, flagged_total = await listing_repo.query_listings(
            db,
            source_code=source_code,
            quality_flag=quality_flag,
            page=page,
            page_size=page_size,
        )
    else:
        all_rows, _ = await listing_repo.query_listings(
            db,
            source_code=source_code,
            page=1,
            page_size=5000,
        )
        flagged_all = [r for r in all_rows if r.quality_flags]
        flagged_total = len(flagged_all)
        start = (page - 1) * page_size
        flagged_rows = flagged_all[start : start + page_size]

    return {
        "live_summary": live_summary,
        "recent_reports": recent_reports,
        "flagged_total": flagged_total,
        "flagged_listings": [
            {
                "id": r.id,
                "source_code": r.source_code,
                "external_id": r.external_id,
                "title": r.title,
                "canonical_url": r.canonical_url,
                "category": r.category,
                "city": r.city,
                "price_raw": r.price_raw,
                "quality_score": r.quality_score,
                "quality_flags": list(r.quality_flags or []),
                "is_valid": r.is_valid,
            }
            for r in flagged_rows
        ],
    }
