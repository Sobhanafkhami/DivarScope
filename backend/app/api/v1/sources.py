"""Multi-source registry management and healthcheck endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.deps import get_source_registry
from backend.app.crawler.adapters.registry import SourceRegistry
from backend.app.database.session import get_db
from backend.app.schemas.source import SourceHealthOut, SourceOut, SourceUpdateRequest
from backend.app.services.source_service import SourceService

router = APIRouter(prefix="/sources", tags=["Sources"])


@router.get("", response_model=list[SourceOut])
async def list_sources(
    db: AsyncSession = Depends(get_db),
    registry: SourceRegistry = Depends(get_source_registry),
) -> list[dict]:
    """List all registered classified-ad sources with sanitized configs, health, and stats."""
    service = SourceService(registry=registry)
    return await service.list_sources(db)


@router.get("/{source_code}", response_model=SourceOut)
async def get_source(
    source_code: str,
    db: AsyncSession = Depends(get_db),
    registry: SourceRegistry = Depends(get_source_registry),
) -> dict:
    """Get details, capabilities, and collection stats for one source."""
    service = SourceService(registry=registry)
    return await service.get_source(db, source_code)


@router.patch("/{source_code}", response_model=SourceOut)
async def update_source(
    source_code: str,
    payload: SourceUpdateRequest,
    db: AsyncSession = Depends(get_db),
    registry: SourceRegistry = Depends(get_source_registry),
) -> dict:
    """Enable/disable a source or update non-sensitive source settings."""
    service = SourceService(registry=registry)
    return await service.update_source(
        db,
        source_code,
        is_enabled=payload.is_enabled,
        config_updates=payload.config,
    )


@router.post("/{source_code}/healthcheck", response_model=SourceHealthOut)
async def check_source_health(
    source_code: str,
    db: AsyncSession = Depends(get_db),
    registry: SourceRegistry = Depends(get_source_registry),
) -> dict:
    """Run an on-demand healthcheck against the source adapter."""
    service = SourceService(registry=registry)
    return await service.run_healthcheck(db, source_code)
