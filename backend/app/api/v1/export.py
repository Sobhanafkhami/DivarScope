"""Domain-independent dataset export preview and CSV/JSON/Parquet download endpoints."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.database.session import get_db
from backend.app.schemas.export import ExportPreviewOut, ExportRequest
from backend.app.services.export_service import ExportService

router = APIRouter(prefix="/export", tags=["Export"])


def _parse_int_csv(raw: Optional[str]) -> list[int]:
    if not raw:
        return []
    out: list[int] = []
    for part in raw.split(","):
        part = part.strip()
        if part.isdigit():
            out.append(int(part))
    return out


def _parse_str_csv(raw: Optional[str]) -> list[str]:
    if not raw:
        return []
    return [p.strip().lower() for p in raw.split(",") if p.strip()]


@router.get("/preview", response_model=ExportPreviewOut)
async def preview_export(
    format: str = Query(default="csv"),
    tier: str = Query(default="cleaned"),
    keyword_ids: Optional[str] = Query(default=None, description="Comma-separated keyword IDs"),
    job_id: Optional[str] = Query(default=None),
    source_codes: Optional[str] = Query(default=None, description="Comma-separated source codes"),
    category: Optional[str] = Query(default=None),
    city: Optional[str] = Query(default=None),
    location: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    min_price: Optional[int] = Query(default=None, ge=0),
    max_price: Optional[int] = Query(default=None, ge=0),
    date_from: Optional[datetime] = Query(default=None),
    date_to: Optional[datetime] = Query(default=None),
    include_history: bool = Query(default=False),
    flatten_attributes: bool = Query(default=False),
    include_contacts: bool = Query(default=False),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Preview export record count, available columns, missing value stats, and estimated file size."""
    service = ExportService()
    return await service.preview_export(
        db,
        format=format,
        tier=tier,
        keyword_ids=_parse_int_csv(keyword_ids),
        job_id=job_id,
        source_codes=_parse_str_csv(source_codes),
        category=category,
        city=city,
        location=location,
        status=status,
        min_price=min_price,
        max_price=max_price,
        date_from=date_from,
        date_to=date_to,
        include_history=include_history,
        flatten_attributes=flatten_attributes,
        include_contacts=include_contacts,
    )


@router.post("")
async def export_dataset(
    payload: ExportRequest,
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Generate and stream a filtered CSV, JSON, or Parquet export across Raw, Cleaned, or Complete tiers."""
    service = ExportService()
    raw_bytes, media_type, row_count = await service.generate_export(
        db,
        format=payload.format,
        tier=payload.tier,
        keyword_ids=payload.keyword_ids,
        job_id=payload.job_id,
        source_codes=payload.source_codes,
        category=payload.category,
        city=payload.city,
        location=payload.location,
        status=payload.status,
        min_price=payload.min_price,
        max_price=payload.max_price,
        date_from=payload.date_from,
        date_to=payload.date_to,
        include_history=payload.include_history,
        flatten_attributes=payload.flatten_attributes,
        include_contacts=payload.include_contacts,
    )
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    filename = f"divarscope_{payload.tier}_{ts}.{payload.format}"
    return Response(
        content=raw_bytes,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Export-Row-Count": str(row_count),
            "X-Export-Tier": payload.tier,
        },
    )
