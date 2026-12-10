"""Universal listings search, dynamic details, and historical snapshot timeline endpoints."""

from __future__ import annotations

import math
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.deps import get_divar_auth_service
from backend.app.core.exceptions import ResourceNotFoundError
from backend.app.database.session import get_db
from backend.app.models.listing import Listing
from backend.app.repositories.listing_repo import ListingRepository
from backend.app.repositories.snapshot_repo import SnapshotRepository
from backend.app.schemas.divar_auth import ListingContactFetchResponse
from backend.app.schemas.listing import (
    ListingDetailOut,
    ListingSnapshotOut,
    PaginatedListingsOut,
    RecentChangeOut,
)
from backend.app.services.divar_auth_service import DivarAuthService

router = APIRouter(prefix="/listings", tags=["Listings"])


def _serialize_matched_keywords(item: Listing) -> list[dict]:
    out: list[dict] = []
    for lnk in item.keyword_links or []:
        if lnk.keyword is None:
            continue
        out.append(
            {
                "keyword_id": lnk.keyword_id,
                "original_keyword": lnk.keyword.original_keyword,
                "normalized_keyword": lnk.keyword.normalized_keyword,
                "match_type": lnk.match_type,
                "matched_in": list(lnk.matched_in or []),
                "relevance_score": lnk.relevance_score,
            }
        )
    return out


def _serialize_summary(item: Listing) -> dict:
    return {
        "id": item.id,
        "source_id": item.source_id,
        "source_code": item.source_code,
        "external_id": item.external_id,
        "canonical_url": item.canonical_url,
        "title": item.title,
        "category": item.category,
        "subcategory": item.subcategory,
        "city": item.city,
        "location": item.location,
        "price_amount": item.price_amount,
        "price_raw": item.price_raw,
        "price_currency": item.price_currency,
        "price_type": item.price_type,
        "seller_type": item.seller_type,
        "contact_phone": item.contact_phone,
        "contact_status": item.contact_status,
        "contact_fetched_at": item.contact_fetched_at,
        "status": item.status,
        "quality_score": item.quality_score,
        "quality_flags": list(item.quality_flags or []),
        "is_valid": item.is_valid,
        "observation_count": item.observation_count,
        "attributes_count": len(item.attributes or {}),
        "images_count": len(item.images or []),
        "published_at": item.published_at,
        "first_seen_at": item.first_seen_at,
        "last_seen_at": item.last_seen_at,
        "last_updated_at": item.last_updated_at,
        "matched_keywords": _serialize_matched_keywords(item),
    }


@router.get("", response_model=PaginatedListingsOut)
async def list_listings(
    search: Optional[str] = Query(default=None),
    keyword_id: Optional[int] = Query(default=None),
    source_code: Optional[str] = Query(default=None),
    job_id: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    subcategory: Optional[str] = Query(default=None),
    city: Optional[str] = Query(default=None),
    location: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    min_price: Optional[int] = Query(default=None, ge=0),
    max_price: Optional[int] = Query(default=None, ge=0),
    date_from: Optional[datetime] = Query(default=None),
    date_to: Optional[datetime] = Query(default=None),
    is_valid: Optional[bool] = Query(default=None),
    quality_flag: Optional[str] = Query(default=None),
    sort_by: str = Query(default="last_seen_at"),
    sort_dir: str = Query(default="desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
) -> dict:
    repo = ListingRepository()
    rows, total = await repo.query_listings(
        db,
        search=search,
        keyword_id=keyword_id,
        source_code=source_code,
        job_id=job_id,
        category=category,
        subcategory=subcategory,
        city=city,
        location=location,
        status=status,
        min_price=min_price,
        max_price=max_price,
        date_from=date_from,
        date_to=date_to,
        is_valid=is_valid,
        quality_flag=quality_flag,
        sort_by=sort_by,
        sort_dir=sort_dir,
        page=page,
        page_size=page_size,
    )
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
        "items": [_serialize_summary(r) for r in rows],
    }


@router.get("/changes/recent", response_model=list[RecentChangeOut])
async def list_recent_changes(
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    """List recent meaningful listing updates (price, title, description, attributes, status)."""
    snap_repo = SnapshotRepository()
    snaps = await snap_repo.list_recent_changes(db, limit=limit)
    out: list[dict] = []
    for s in snaps:
        if s.listing is None:
            continue
        out.append(
            {
                "snapshot_id": s.id,
                "listing_id": s.listing_id,
                "source_code": s.listing.source_code,
                "external_id": s.listing.external_id,
                "title": s.listing.title or s.title,
                "canonical_url": s.listing.canonical_url,
                "snapshot_version": s.snapshot_version,
                "price_amount": s.price_amount,
                "status": s.status,
                "changed_fields": list(s.changed_fields or []),
                "change_summary": dict(s.change_summary or {}),
                "observed_at": s.observed_at,
            }
        )
    return out


@router.get("/{listing_id}", response_model=ListingDetailOut)
async def get_listing_detail(
    listing_id: int,
    db: AsyncSession = Depends(get_db),
) -> dict:
    repo = ListingRepository()
    item = await repo.get_by_id(db, listing_id)
    if item is None:
        raise ResourceNotFoundError(f"Listing ID {listing_id} not found.")
    base = _serialize_summary(item)
    base.update(
        {
            "description": item.description,
            "latitude": item.latitude,
            "longitude": item.longitude,
            "attributes": dict(item.attributes or {}),
            "images": list(item.images or []),
            "raw_payload": dict(item.raw_payload or {}),
            "content_hash": item.content_hash,
            "updated_at": item.updated_at,
            "snapshots_count": len(item.snapshots or []),
        }
    )
    return base


@router.get("/{listing_id}/history", response_model=list[ListingSnapshotOut])
async def get_listing_history(
    listing_id: int,
    db: AsyncSession = Depends(get_db),
) -> list:
    repo = ListingRepository()
    item = await repo.get_by_id(db, listing_id)
    if item is None:
        raise ResourceNotFoundError(f"Listing ID {listing_id} not found.")
    snap_repo = SnapshotRepository()
    return await snap_repo.list_for_listing(db, listing_id)


@router.post("/{listing_id}/fetch-contact", response_model=ListingContactFetchResponse)
async def fetch_listing_contact(
    listing_id: int,
    force_refresh: bool = Query(default=False),
    db: AsyncSession = Depends(get_db),
    auth_service: DivarAuthService = Depends(get_divar_auth_service),
) -> dict:
    """On-demand rate-limited seller phone lookup for a single Divar listing using the connected account."""
    return await auth_service.fetch_contact_for_listing(
        db,
        listing_id,
        force_refresh=force_refresh,
    )
