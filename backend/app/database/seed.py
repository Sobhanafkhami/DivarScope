"""Idempotent database seeding synchronizing registered source adapters."""

from __future__ import annotations

from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.crawler.adapters.registry import SourceRegistry, get_default_source_registry


async def seed_sources(
    session: AsyncSession, registry: Optional[SourceRegistry] = None
) -> list[str]:
    """Synchronize all registered sources in SourceRegistry into the database."""
    reg = registry or get_default_source_registry()
    return await reg.sync_to_db(session)
