"""Repository for append-only historical listing snapshots and change timelines."""

from __future__ import annotations

from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.models.listing_snapshot import ListingSnapshot


class SnapshotRepository:
    """Queries immutable listing snapshots and recent change events."""

    async def list_for_listing(
        self, session: AsyncSession, listing_id: int
    ) -> list[ListingSnapshot]:
        stmt = (
            select(ListingSnapshot)
            .where(ListingSnapshot.listing_id == listing_id)
            .order_by(ListingSnapshot.snapshot_version.desc(), ListingSnapshot.observed_at.desc())
        )
        result = await session.execute(stmt)
        return list(result.scalars().all())

    async def get_latest_for_listing(
        self, session: AsyncSession, listing_id: int
    ) -> Optional[ListingSnapshot]:
        stmt = (
            select(ListingSnapshot)
            .where(ListingSnapshot.listing_id == listing_id)
            .order_by(ListingSnapshot.snapshot_version.desc())
            .limit(1)
        )
        result = await session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_recent_changes(
        self, session: AsyncSession, *, limit: int = 50
    ) -> list[ListingSnapshot]:
        """Return most recent snapshots that represent actual changes (version > 1)."""
        stmt = (
            select(ListingSnapshot)
            .options(selectinload(ListingSnapshot.listing))
            .where(ListingSnapshot.snapshot_version > 1)
            .order_by(ListingSnapshot.observed_at.desc())
            .limit(limit)
        )
        result = await session.execute(stmt)
        return list(result.scalars().all())
