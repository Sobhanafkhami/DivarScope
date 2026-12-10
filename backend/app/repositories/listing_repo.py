"""Transaction-safe repository for universal listings, keyword links, and historical snapshots."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from sqlalchemy import asc, desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.crawler.pipelines.snapshots import compute_listing_diff
from backend.app.database.base import utcnow
from backend.app.models.listing import Listing
from backend.app.models.listing_keyword import ListingKeyword
from backend.app.models.listing_snapshot import ListingSnapshot


class ListingRepository:
    """Handles source-aware deduplication, snapshot versioning, keyword linking, and flexible queries."""

    async def get_by_id(
        self, session: AsyncSession, listing_id: int
    ) -> Optional[Listing]:
        stmt = (
            select(Listing)
            .options(
                selectinload(Listing.keyword_links).selectinload(ListingKeyword.keyword),
                selectinload(Listing.snapshots),
            )
            .where(Listing.id == listing_id)
        )
        result = await session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_source_external_id(
        self, session: AsyncSession, source_id: int, external_id: str
    ) -> Optional[Listing]:
        stmt = (
            select(Listing)
            .options(selectinload(Listing.keyword_links))
            .where(
                Listing.source_id == source_id,
                Listing.external_id == external_id,
            )
        )
        result = await session.execute(stmt)
        return result.scalar_one_or_none()

    async def upsert_listing(
        self,
        session: AsyncSession,
        *,
        source_id: int,
        source_code: str,
        payload: dict[str, Any],
        keyword_id: Optional[int] = None,
        match_type: str = "search_result",
        matched_in: Optional[list[str]] = None,
        relevance_score: float = 0.5,
        job_id: Optional[str] = None,
        observed_at: Optional[datetime] = None,
        commit: bool = True,
    ) -> tuple[Listing, str]:
        """Deduplicated transaction-safe upsert by (source_id, external_id).

        Returns (listing, outcome) where outcome is one of:
        - 'saved': brand-new listing inserted + initial snapshot v1 created
        - 'updated': existing listing had meaningful changes + new snapshot appended
        - 'duplicate': existing listing observed again with no meaningful change (keyword link still updated)
        """
        now = observed_at or utcnow()
        external_id = str(payload["external_id"]).strip()
        existing = await self.get_by_source_external_id(session, source_id, external_id)

        if existing is None:
            listing = Listing(
                source_id=source_id,
                source_code=source_code,
                external_id=external_id,
                canonical_url=payload["canonical_url"],
                title=payload.get("title"),
                normalized_title=payload.get("normalized_title"),
                description=payload.get("description"),
                normalized_description=payload.get("normalized_description"),
                category=payload.get("category"),
                subcategory=payload.get("subcategory"),
                city=payload.get("city"),
                location=payload.get("location"),
                latitude=payload.get("latitude"),
                longitude=payload.get("longitude"),
                price_amount=payload.get("price_amount"),
                price_raw=payload.get("price_raw"),
                price_currency=payload.get("price_currency"),
                price_type=payload.get("price_type"),
                seller_type=payload.get("seller_type"),
                attributes=dict(payload.get("attributes") or {}),
                images=list(payload.get("images") or []),
                published_at=payload.get("published_at"),
                updated_at=payload.get("updated_at"),
                first_seen_at=now,
                last_seen_at=now,
                last_updated_at=now,
                status=payload.get("status") or "active",
                raw_payload=dict(payload.get("raw_payload") or {}),
                content_hash=payload["content_hash"],
                quality_score=float(payload.get("quality_score", 1.0)),
                quality_flags=list(payload.get("quality_flags") or []),
                is_valid=bool(payload.get("is_valid", True)),
                observation_count=1,
                last_job_id=job_id,
                created_at=now,
            )
            session.add(listing)
            await session.flush()

            snapshot = ListingSnapshot(
                listing_id=listing.id,
                job_id=job_id,
                snapshot_version=1,
                title=listing.title,
                description=listing.description,
                price_amount=listing.price_amount,
                price_raw=listing.price_raw,
                price_currency=listing.price_currency,
                status=listing.status,
                attributes=dict(listing.attributes),
                content_hash=listing.content_hash,
                changed_fields=[],
                change_summary={},
                observed_at=now,
            )
            session.add(snapshot)
            outcome = "saved"
        else:
            prev_state = {
                "price_amount": existing.price_amount,
                "price_raw": existing.price_raw,
                "title": existing.title,
                "description": existing.description,
                "status": existing.status,
                "attributes": existing.attributes or {},
            }
            curr_state = {
                "price_amount": payload.get("price_amount"),
                "price_raw": payload.get("price_raw"),
                "title": payload.get("title"),
                "description": payload.get("description"),
                "status": payload.get("status") or existing.status or "active",
                "attributes": dict(payload.get("attributes") or {}),
            }
            diff = compute_listing_diff(prev_state, curr_state)

            existing.last_seen_at = now
            existing.observation_count = int(existing.observation_count or 1) + 1
            existing.last_job_id = job_id or existing.last_job_id

            if diff.has_meaningful_change or existing.content_hash != payload["content_hash"]:
                existing.canonical_url = payload.get("canonical_url") or existing.canonical_url
                existing.title = payload.get("title")
                existing.normalized_title = payload.get("normalized_title")
                existing.description = payload.get("description")
                existing.normalized_description = payload.get("normalized_description")
                existing.category = payload.get("category") or existing.category
                existing.subcategory = payload.get("subcategory") or existing.subcategory
                existing.city = payload.get("city") or existing.city
                existing.location = payload.get("location") or existing.location
                existing.latitude = (
                    payload["latitude"] if payload.get("latitude") is not None else existing.latitude
                )
                existing.longitude = (
                    payload["longitude"]
                    if payload.get("longitude") is not None
                    else existing.longitude
                )
                existing.price_amount = payload.get("price_amount")
                existing.price_raw = payload.get("price_raw")
                existing.price_currency = payload.get("price_currency")
                existing.price_type = payload.get("price_type")
                existing.seller_type = payload.get("seller_type") or existing.seller_type
                existing.attributes = dict(payload.get("attributes") or {})
                if payload.get("images"):
                    existing.images = list(payload["images"])
                if payload.get("updated_at") is not None:
                    existing.updated_at = payload["updated_at"]
                existing.status = curr_state["status"]
                existing.raw_payload = dict(payload.get("raw_payload") or existing.raw_payload or {})
                existing.content_hash = payload["content_hash"]
                existing.quality_score = float(payload.get("quality_score", existing.quality_score))
                existing.quality_flags = list(payload.get("quality_flags") or [])
                existing.is_valid = bool(payload.get("is_valid", existing.is_valid))
                existing.last_updated_at = now

                # Determine next snapshot version cleanly
                max_ver = (
                    await session.execute(
                        select(func.max(ListingSnapshot.snapshot_version)).where(
                            ListingSnapshot.listing_id == existing.id
                        )
                    )
                ).scalar_one()
                next_ver = int(max_ver or 0) + 1
                session.add(
                    ListingSnapshot(
                        listing_id=existing.id,
                        job_id=job_id,
                        snapshot_version=next_ver,
                        title=existing.title,
                        description=existing.description,
                        price_amount=existing.price_amount,
                        price_raw=existing.price_raw,
                        price_currency=existing.price_currency,
                        status=existing.status,
                        attributes=dict(existing.attributes),
                        content_hash=existing.content_hash,
                        changed_fields=diff.changed_fields,
                        change_summary=diff.change_summary,
                        observed_at=now,
                    )
                )
                outcome = "updated"
            else:
                outcome = "duplicate"
            listing = existing

        # Always associate keyword without duplicating listing
        if keyword_id is not None:
            await self._upsert_keyword_link(
                session,
                listing_id=listing.id,
                keyword_id=keyword_id,
                job_id=job_id,
                match_type=match_type,
                matched_in=matched_in or ["search_result"],
                relevance_score=relevance_score,
                matched_at=now,
            )

        if commit:
            await session.commit()
        return listing, outcome

    async def bulk_upsert_batch(
        self,
        session: AsyncSession,
        items: list[dict[str, Any]],
    ) -> dict[str, int]:
        """Persist a batch of processed listing items inside a single atomic transaction."""
        counts = {"saved": 0, "updated": 0, "duplicate": 0}
        for item in items:
            _listing, outcome = await self.upsert_listing(
                session,
                source_id=item["source_id"],
                source_code=item["source_code"],
                payload=item["payload"],
                keyword_id=item.get("keyword_id"),
                match_type=item.get("match_type", "search_result"),
                matched_in=item.get("matched_in"),
                relevance_score=float(item.get("relevance_score", 0.5)),
                job_id=item.get("job_id"),
                observed_at=item.get("observed_at"),
                commit=False,
            )
            counts[outcome] = counts.get(outcome, 0) + 1
        await session.commit()
        return counts

    async def _upsert_keyword_link(
        self,
        session: AsyncSession,
        *,
        listing_id: int,
        keyword_id: int,
        job_id: Optional[str],
        match_type: str,
        matched_in: list[str],
        relevance_score: float,
        matched_at: datetime,
    ) -> ListingKeyword:
        stmt = select(ListingKeyword).where(
            ListingKeyword.listing_id == listing_id,
            ListingKeyword.keyword_id == keyword_id,
        )
        link = (await session.execute(stmt)).scalar_one_or_none()
        if link is None:
            link = ListingKeyword(
                listing_id=listing_id,
                keyword_id=keyword_id,
                job_id=job_id,
                match_type=match_type,
                matched_in=list(matched_in),
                relevance_score=round(float(relevance_score), 4),
                first_matched_at=matched_at,
                last_matched_at=matched_at,
            )
            session.add(link)
            await session.flush()
            return link

        link.last_matched_at = matched_at
        if job_id:
            link.job_id = job_id
        if relevance_score >= link.relevance_score:
            link.relevance_score = round(float(relevance_score), 4)
            link.match_type = match_type
            link.matched_in = list(matched_in)
        return link

    async def mark_unavailable(
        self,
        session: AsyncSession,
        *,
        source_id: int,
        external_id: str,
        job_id: Optional[str] = None,
    ) -> Optional[Listing]:
        """Mark an existing listing as unavailable and record a status-change snapshot."""
        existing = await self.get_by_source_external_id(session, source_id, external_id)
        if existing is None or existing.status == "unavailable":
            return existing
        now = utcnow()
        old_status = existing.status
        existing.status = "unavailable"
        existing.last_seen_at = now
        existing.last_updated_at = now

        max_ver = (
            await session.execute(
                select(func.max(ListingSnapshot.snapshot_version)).where(
                    ListingSnapshot.listing_id == existing.id
                )
            )
        ).scalar_one()
        session.add(
            ListingSnapshot(
                listing_id=existing.id,
                job_id=job_id,
                snapshot_version=int(max_ver or 0) + 1,
                title=existing.title,
                description=existing.description,
                price_amount=existing.price_amount,
                price_raw=existing.price_raw,
                price_currency=existing.price_currency,
                status="unavailable",
                attributes=dict(existing.attributes or {}),
                content_hash=existing.content_hash,
                changed_fields=["status"],
                change_summary={"status": {"old": old_status, "new": "unavailable"}},
                observed_at=now,
            )
        )
        await session.commit()
        return existing

    async def query_listings(
        self,
        session: AsyncSession,
        *,
        search: Optional[str] = None,
        keyword_id: Optional[int] = None,
        keyword_ids: Optional[list[int]] = None,
        source_code: Optional[str] = None,
        source_codes: Optional[list[str]] = None,
        job_id: Optional[str] = None,
        category: Optional[str] = None,
        subcategory: Optional[str] = None,
        city: Optional[str] = None,
        location: Optional[str] = None,
        status: Optional[str] = None,
        min_price: Optional[int] = None,
        max_price: Optional[int] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
        is_valid: Optional[bool] = None,
        quality_flag: Optional[str] = None,
        sort_by: str = "last_seen_at",
        sort_dir: str = "desc",
        page: int = 1,
        page_size: int = 25,
        load_snapshots: bool = False,
    ) -> tuple[list[Listing], int]:
        """Flexible category-agnostic search, filter, sort, and paginate query."""
        stmt = select(Listing)
        count_stmt = select(func.count(func.distinct(Listing.id)))

        filters = []

        if keyword_id is not None or (keyword_ids and len(keyword_ids) > 0):
            target_kw_ids = list(keyword_ids or [])
            if keyword_id is not None:
                target_kw_ids.append(keyword_id)
            subq = select(ListingKeyword.listing_id).where(
                ListingKeyword.keyword_id.in_(target_kw_ids)
            )
            filters.append(Listing.id.in_(subq))

        if source_code:
            filters.append(Listing.source_code == source_code.strip().lower())
        if source_codes:
            cleaned_codes = [c.strip().lower() for c in source_codes if c.strip()]
            if cleaned_codes:
                filters.append(Listing.source_code.in_(cleaned_codes))
        if job_id:
            filters.append(Listing.last_job_id == job_id)
        if category:
            filters.append(Listing.category.ilike(f"%{category.strip()}%"))
        if subcategory:
            filters.append(Listing.subcategory.ilike(f"%{subcategory.strip()}%"))
        if city:
            filters.append(Listing.city.ilike(f"%{city.strip()}%"))
        if location:
            loc_pat = f"%{location.strip()}%"
            filters.append(or_(Listing.location.ilike(loc_pat), Listing.city.ilike(loc_pat)))
        if status:
            filters.append(Listing.status == status.strip().lower())
        if min_price is not None:
            filters.append(Listing.price_amount >= min_price)
        if max_price is not None:
            filters.append(Listing.price_amount <= max_price)
        if date_from is not None:
            filters.append(Listing.first_seen_at >= date_from)
        if date_to is not None:
            filters.append(Listing.first_seen_at <= date_to)
        if is_valid is not None:
            filters.append(Listing.is_valid.is_(is_valid))
        if search and search.strip():
            pat = f"%{search.strip()}%"
            filters.append(
                or_(
                    Listing.title.ilike(pat),
                    Listing.normalized_title.ilike(pat),
                    Listing.description.ilike(pat),
                    Listing.location.ilike(pat),
                    Listing.category.ilike(pat),
                    Listing.subcategory.ilike(pat),
                    Listing.external_id.ilike(pat),
                )
            )

        for flt in filters:
            stmt = stmt.where(flt)
            count_stmt = count_stmt.where(flt)

        sort_map = {
            "last_seen_at": Listing.last_seen_at,
            "first_seen_at": Listing.first_seen_at,
            "published_at": Listing.published_at,
            "last_updated_at": Listing.last_updated_at,
            "price_amount": Listing.price_amount,
            "quality_score": Listing.quality_score,
            "created_at": Listing.created_at,
            "title": Listing.title,
        }
        sort_col = sort_map.get(sort_by, Listing.last_seen_at)
        order_expr = asc(sort_col) if sort_dir.lower() == "asc" else desc(sort_col)

        load_opts = [selectinload(Listing.keyword_links).selectinload(ListingKeyword.keyword)]
        if load_snapshots:
            load_opts.append(selectinload(Listing.snapshots))

        stmt = stmt.options(*load_opts).order_by(order_expr, Listing.id.desc())

        if quality_flag:
            # Portable filtering across both PostgreSQL JSONB and SQLite JSON
            all_rows = list((await session.execute(stmt)).scalars().all())
            filtered = [r for r in all_rows if quality_flag in (r.quality_flags or [])]
            total = len(filtered)
            start = (max(1, page) - 1) * max(1, page_size)
            return filtered[start : start + page_size], total

        total = int((await session.execute(count_stmt)).scalar_one() or 0)
        offset = (max(1, page) - 1) * max(1, page_size)
        rows = list((await session.execute(stmt.offset(offset).limit(page_size))).scalars().all())
        return rows, total

    async def update_contact_info(
        self,
        session: AsyncSession,
        listing_id: int,
        *,
        contact_phone: Optional[str],
        contact_status: str,
        fetched_at: Optional[datetime] = None,
    ) -> Optional[Listing]:
        """Persist opt-in authenticated seller contact result on a listing."""
        item = await self.get_by_id(session, listing_id)
        if item is None:
            return None
        if contact_phone is not None:
            item.contact_phone = contact_phone
        item.contact_status = contact_status
        item.contact_fetched_at = fetched_at or utcnow()
        await session.commit()
        await session.refresh(item)
        return item

    async def query_contact_queue_candidates(
        self,
        session: AsyncSession,
        *,
        source_code: str = "divar",
        limit: int = 25,
        skip_unavailable: bool = True,
        search: Optional[str] = None,
        keyword_id: Optional[int] = None,
        category: Optional[str] = None,
        city: Optional[str] = None,
        location: Optional[str] = None,
        min_price: Optional[int] = None,
        max_price: Optional[int] = None,
        is_valid: Optional[bool] = None,
    ) -> tuple[list[Listing], int]:
        """Find unfetched Divar listings eligible for the capped contact lookup queue."""
        filters = [
            Listing.source_code == source_code.strip().lower(),
            or_(Listing.contact_phone.is_(None), Listing.contact_phone == ""),
            Listing.status == "active",
        ]
        if skip_unavailable:
            filters.append(
                or_(
                    Listing.contact_status.is_(None),
                    Listing.contact_status.notin_(["chat_only", "hidden", "not_found", "unavailable"]),
                )
            )
        if keyword_id is not None:
            subq = select(ListingKeyword.listing_id).where(ListingKeyword.keyword_id == keyword_id)
            filters.append(Listing.id.in_(subq))
        if category:
            filters.append(Listing.category.ilike(f"%{category.strip()}%"))
        if city:
            filters.append(Listing.city.ilike(f"%{city.strip()}%"))
        if location:
            loc_pat = f"%{location.strip()}%"
            filters.append(or_(Listing.location.ilike(loc_pat), Listing.city.ilike(loc_pat)))
        if min_price is not None:
            filters.append(Listing.price_amount >= min_price)
        if max_price is not None:
            filters.append(Listing.price_amount <= max_price)
        if is_valid is not None:
            filters.append(Listing.is_valid.is_(is_valid))
        if search and search.strip():
            pat = f"%{search.strip()}%"
            filters.append(
                or_(
                    Listing.title.ilike(pat),
                    Listing.description.ilike(pat),
                    Listing.location.ilike(pat),
                    Listing.external_id.ilike(pat),
                )
            )

        count_stmt = select(func.count(func.distinct(Listing.id))).where(*filters)
        total = int((await session.execute(count_stmt)).scalar_one() or 0)

        stmt = (
            select(Listing)
            .where(*filters)
            .order_by(desc(Listing.last_seen_at), desc(Listing.id))
            .limit(max(1, limit))
        )
        rows = list((await session.execute(stmt)).scalars().all())
        return rows, total
