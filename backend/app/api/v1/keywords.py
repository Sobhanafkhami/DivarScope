"""Universal keyword management CRUD and schedule configuration endpoints."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.exceptions import ResourceNotFoundError
from backend.app.database.session import get_db
from backend.app.repositories.keyword_repo import KeywordRepository
from backend.app.schemas.keyword import KeywordCreateRequest, KeywordOut, KeywordUpdateRequest

router = APIRouter(prefix="/keywords", tags=["Keywords"])


def _serialize_kw(kw, linked_count: int = 0) -> dict:
    return {
        "id": kw.id,
        "original_keyword": kw.original_keyword,
        "normalized_keyword": kw.normalized_keyword,
        "match_mode": kw.match_mode,
        "is_enabled": kw.is_enabled,
        "schedule_enabled": kw.schedule_enabled,
        "schedule_interval_minutes": kw.schedule_interval_minutes,
        "next_run_at": kw.next_run_at,
        "last_run_at": kw.last_run_at,
        "last_success_at": kw.last_success_at,
        "last_status": kw.last_status,
        "last_error": kw.last_error,
        "discovered_count": kw.discovered_count,
        "saved_count": kw.saved_count,
        "linked_listings_count": linked_count,
        "preferred_sources": list(kw.preferred_sources or []),
        "cities": list(kw.cities or []),
        "max_pages": kw.max_pages,
        "created_at": kw.created_at,
        "updated_at": kw.updated_at,
    }


@router.get("", response_model=list[KeywordOut])
async def list_keywords(
    enabled_only: bool = Query(default=False),
    search: Optional[str] = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    """List user-defined keywords along with scheduling state and collection statistics."""
    repo = KeywordRepository()
    items = await repo.list_all(db, enabled_only=enabled_only, search=search)
    counts = await repo.get_linked_listing_counts(db)
    return [_serialize_kw(kw, counts.get(kw.id, 0)) for kw in items]


@router.post("", response_model=KeywordOut, status_code=status.HTTP_201_CREATED)
async def create_keyword(
    payload: KeywordCreateRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Create a new keyword with optional recurring schedule configuration."""
    repo = KeywordRepository()
    kw = await repo.create(
        db,
        original_keyword=payload.original_keyword,
        match_mode=payload.match_mode,
        is_enabled=payload.is_enabled,
        schedule_enabled=payload.schedule_enabled,
        schedule_interval_minutes=payload.schedule_interval_minutes,
        preferred_sources=payload.preferred_sources,
        cities=payload.cities,
        max_pages=payload.max_pages,
    )
    return _serialize_kw(kw, 0)


@router.get("/{keyword_id}", response_model=KeywordOut)
async def get_keyword(
    keyword_id: int,
    db: AsyncSession = Depends(get_db),
) -> dict:
    repo = KeywordRepository()
    kw = await repo.get_by_id(db, keyword_id)
    if kw is None:
        raise ResourceNotFoundError(f"Keyword ID {keyword_id} not found.")
    counts = await repo.get_linked_listing_counts(db)
    return _serialize_kw(kw, counts.get(kw.id, 0))


@router.patch("/{keyword_id}", response_model=KeywordOut)
async def update_keyword(
    keyword_id: int,
    payload: KeywordUpdateRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    repo = KeywordRepository()
    kw = await repo.get_by_id(db, keyword_id)
    if kw is None:
        raise ResourceNotFoundError(f"Keyword ID {keyword_id} not found.")
    updated = await repo.update(db, kw, **payload.model_dump(exclude_unset=True))
    counts = await repo.get_linked_listing_counts(db)
    return _serialize_kw(updated, counts.get(updated.id, 0))


@router.delete("/{keyword_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_keyword(
    keyword_id: int,
    db: AsyncSession = Depends(get_db),
) -> None:
    repo = KeywordRepository()
    kw = await repo.get_by_id(db, keyword_id)
    if kw is None:
        raise ResourceNotFoundError(f"Keyword ID {keyword_id} not found.")
    await repo.delete(db, kw)
