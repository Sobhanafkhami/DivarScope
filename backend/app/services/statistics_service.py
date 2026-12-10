"""Universal dashboard, keyword performance, and category distribution analytics service."""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models.collection_job import CollectionJob
from backend.app.models.keyword import Keyword
from backend.app.models.listing import Listing
from backend.app.models.listing_keyword import ListingKeyword
from backend.app.models.listing_snapshot import ListingSnapshot
from backend.app.models.source import Source


class StatisticsService:
    """Computes domain-independent operational KPIs, keyword stats, and category breakdowns."""

    async def get_dashboard_statistics(
        self,
        session: AsyncSession,
        *,
        worker_state: str = "idle",
    ) -> dict[str, Any]:
        total_listings = int(
            (await session.execute(select(func.count(Listing.id)))).scalar_one() or 0
        )
        valid_listings = int(
            (
                await session.execute(
                    select(func.count(Listing.id)).where(Listing.is_valid.is_(True))
                )
            ).scalar_one()
            or 0
        )

        today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        listings_today = int(
            (
                await session.execute(
                    select(func.count(Listing.id)).where(Listing.first_seen_at >= today_start)
                )
            ).scalar_one()
            or 0
        )

        total_keywords = int(
            (await session.execute(select(func.count(Keyword.id)))).scalar_one() or 0
        )
        active_keywords = int(
            (
                await session.execute(
                    select(func.count(Keyword.id)).where(Keyword.is_enabled.is_(True))
                )
            ).scalar_one()
            or 0
        )

        jobs = list(
            (
                await session.execute(
                    select(CollectionJob).order_by(CollectionJob.started_at.desc())
                )
            )
            .scalars()
            .all()
        )
        total_jobs = len(jobs)
        running_jobs = sum(1 for j in jobs if j.status in {"running", "paused", "pending"})
        completed_jobs = sum(1 for j in jobs if j.status in {"completed", "partial_success"})
        failed_jobs = sum(1 for j in jobs if j.status in {"failed", "stopped_restricted"})

        total_snapshots = int(
            (await session.execute(select(func.count(ListingSnapshot.id)))).scalar_one() or 0
        )
        changed_listings_count = int(
            (
                await session.execute(
                    select(func.count(func.distinct(ListingSnapshot.listing_id))).where(
                        ListingSnapshot.snapshot_version > 1
                    )
                )
            ).scalar_one()
            or 0
        )

        # Collection trends (daily count by first_seen_at)
        all_listings = list((await session.execute(select(Listing))).scalars().all())
        trend_counter: Counter[str] = Counter()
        cat_groups: dict[str, list[Listing]] = defaultdict(list)
        src_counter: Counter[str] = Counter()

        for item in all_listings:
            if item.first_seen_at:
                day_str = item.first_seen_at.strftime("%Y-%m-%d")
                trend_counter[day_str] += 1
            cat_label = item.category or "Uncategorized"
            cat_groups[cat_label].append(item)
            src_counter[item.source_code] += 1

        collection_trends = [
            {"date": day, "count": cnt} for day, cnt in sorted(trend_counter.items())[-14:]
        ]

        category_distribution = []
        for cat_name, items in sorted(cat_groups.items(), key=lambda kv: len(kv[1]), reverse=True)[:12]:
            prices = [x.price_amount for x in items if x.price_amount is not None and x.price_amount > 0]
            avg_p = round(sum(prices) / len(prices), 2) if prices else None
            category_distribution.append(
                {"category": cat_name, "count": len(items), "avg_price": avg_p}
            )

        # Top keywords
        kw_stats = await self.get_keyword_statistics(session)
        top_keywords = [
            {
                "keyword_id": k["keyword_id"],
                "keyword": k["original_keyword"],
                "listings_count": k["listings_count"],
                "avg_relevance": k["avg_relevance"],
                "last_status": k["last_status"],
            }
            for k in kw_stats[:10]
        ]

        # Source distribution
        sources = list((await session.execute(select(Source).order_by(Source.id.asc()))).scalars().all())
        source_distribution = [
            {
                "source_code": s.code,
                "display_name": s.display_name,
                "listings_count": src_counter.get(s.code, 0),
                "health_status": s.health_status,
                "is_enabled": s.is_enabled,
            }
            for s in sources
        ]

        recent_activity = [
            {
                "job_id": j.job_id,
                "name": j.name,
                "status": j.status,
                "source_ids": list(j.source_ids or []),
                "listings_discovered": j.listings_discovered,
                "listings_saved": j.listings_saved,
                "started_at": j.started_at,
                "finished_at": j.finished_at,
            }
            for j in jobs[:10]
        ]

        return {
            "total_listings": total_listings,
            "valid_listings": valid_listings,
            "listings_today": listings_today,
            "total_keywords": total_keywords,
            "active_keywords": active_keywords,
            "running_jobs": running_jobs,
            "completed_jobs": completed_jobs,
            "failed_jobs": failed_jobs,
            "total_jobs": total_jobs,
            "total_snapshots": total_snapshots,
            "changed_listings_count": changed_listings_count,
            "worker_state": worker_state,
            "collection_trends": collection_trends,
            "top_keywords": top_keywords,
            "category_distribution": category_distribution,
            "source_distribution": source_distribution,
            "recent_activity": recent_activity,
        }

    async def get_keyword_statistics(self, session: AsyncSession) -> list[dict[str, Any]]:
        keywords = list((await session.execute(select(Keyword))).scalars().all())
        links_stmt = (
            select(
                ListingKeyword.keyword_id,
                func.count(ListingKeyword.listing_id).label("cnt"),
                func.avg(ListingKeyword.relevance_score).label("avg_rel"),
                func.avg(Listing.price_amount).label("avg_price"),
            )
            .join(Listing, Listing.id == ListingKeyword.listing_id)
            .group_by(ListingKeyword.keyword_id)
        )
        agg_rows = (await session.execute(links_stmt)).all()
        agg_map = {
            int(r.keyword_id): {
                "cnt": int(r.cnt or 0),
                "avg_rel": round(float(r.avg_rel or 0.0), 4),
                "avg_price": round(float(r.avg_price), 2) if r.avg_price is not None else None,
            }
            for r in agg_rows
        }

        out: list[dict[str, Any]] = []
        for kw in keywords:
            info = agg_map.get(kw.id, {"cnt": 0, "avg_rel": 0.0, "avg_price": None})
            out.append(
                {
                    "keyword_id": kw.id,
                    "original_keyword": kw.original_keyword,
                    "normalized_keyword": kw.normalized_keyword,
                    "is_enabled": kw.is_enabled,
                    "schedule_enabled": kw.schedule_enabled,
                    "listings_count": info["cnt"],
                    "discovered_count": kw.discovered_count,
                    "saved_count": kw.saved_count,
                    "avg_price": info["avg_price"],
                    "avg_relevance": info["avg_rel"],
                    "last_status": kw.last_status,
                    "last_success_at": kw.last_success_at,
                }
            )
        out.sort(key=lambda x: (x["listings_count"], x["discovered_count"]), reverse=True)
        return out

    async def get_category_statistics(self, session: AsyncSession) -> list[dict[str, Any]]:
        listings = list((await session.execute(select(Listing))).scalars().all())
        grouped: dict[str, list[Listing]] = defaultdict(list)
        for item in listings:
            grouped[item.category or "Uncategorized"].append(item)

        stats: list[dict[str, Any]] = []
        for cat, items in sorted(grouped.items(), key=lambda kv: len(kv[1]), reverse=True):
            subcats = {x.subcategory for x in items if x.subcategory}
            prices = [x.price_amount for x in items if x.price_amount is not None and x.price_amount > 0]
            stats.append(
                {
                    "category": cat,
                    "subcategories_count": len(subcats),
                    "listings_count": len(items),
                    "avg_price": round(sum(prices) / len(prices), 2) if prices else None,
                    "min_price": min(prices) if prices else None,
                    "max_price": max(prices) if prices else None,
                }
            )
        return stats
