"""Repository for domain-independent data quality reports and live quality summaries."""

from __future__ import annotations

from collections import Counter
from typing import Any, Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.database.base import utcnow
from backend.app.models.data_quality_report import DataQualityReport
from backend.app.models.listing import Listing
from backend.app.models.listing_keyword import ListingKeyword


class QualityRepository:
    """Computes and persists universal data quality reports across all categories."""

    async def compute_live_summary(
        self,
        session: AsyncSession,
        *,
        job_id: Optional[str] = None,
        source_code: Optional[str] = None,
    ) -> dict[str, Any]:
        stmt = select(Listing)
        if job_id:
            stmt = stmt.where(Listing.last_job_id == job_id)
        if source_code:
            stmt = stmt.where(Listing.source_code == source_code)

        listings = list((await session.execute(stmt)).scalars().all())
        total = len(listings)
        valid_count = sum(1 for r in listings if r.is_valid)
        flagged_count = sum(1 for r in listings if r.quality_flags)

        flag_counter: Counter[str] = Counter()
        missing_title = 0
        missing_price = 0
        missing_location = 0
        missing_category = 0
        missing_attributes = 0
        ambiguous_currency = 0

        for item in listings:
            flags = item.quality_flags or []
            for fl in flags:
                flag_counter[str(fl)] += 1
            if not item.title:
                missing_title += 1
            if item.price_amount is None:
                missing_price += 1
            if not item.city and not item.location:
                missing_location += 1
            if not item.category and not item.subcategory:
                missing_category += 1
            if not item.attributes:
                missing_attributes += 1
            if "ambiguous_currency" in flags:
                ambiguous_currency += 1

        # Count multi-keyword associations (listings matched by >1 keyword)
        kw_links_total = (
            await session.execute(select(func.count(ListingKeyword.id)))
        ).scalar_one()
        distinct_linked_listings = (
            await session.execute(select(func.count(func.distinct(ListingKeyword.listing_id))))
        ).scalar_one()
        dup_associations = max(0, int(kw_links_total or 0) - int(distinct_linked_listings or 0))

        avg_score = (
            round(sum(float(r.quality_score) for r in listings) / total, 4) if total > 0 else 0.0
        )

        return {
            "total_records": total,
            "valid_records": valid_count,
            "flagged_records": flagged_count,
            "missing_title_count": missing_title,
            "missing_price_count": missing_price,
            "missing_location_count": missing_location,
            "missing_category_count": missing_category,
            "missing_attributes_count": missing_attributes,
            "ambiguous_currency_count": ambiguous_currency,
            "duplicate_associations_count": dup_associations,
            "average_quality_score": avg_score,
            "flag_breakdown": dict(flag_counter.most_common()),
        }

    async def save_report(
        self,
        session: AsyncSession,
        *,
        job_id: Optional[str] = None,
        source_code: Optional[str] = None,
    ) -> DataQualityReport:
        summary = await self.compute_live_summary(
            session, job_id=job_id, source_code=source_code
        )
        report = DataQualityReport(
            job_id=job_id,
            source_code=source_code,
            total_records=summary["total_records"],
            valid_records=summary["valid_records"],
            flagged_records=summary["flagged_records"],
            missing_title_count=summary["missing_title_count"],
            missing_price_count=summary["missing_price_count"],
            missing_location_count=summary["missing_location_count"],
            missing_category_count=summary["missing_category_count"],
            missing_attributes_count=summary["missing_attributes_count"],
            ambiguous_currency_count=summary["ambiguous_currency_count"],
            duplicate_associations_count=summary["duplicate_associations_count"],
            average_quality_score=summary["average_quality_score"],
            flag_breakdown=summary["flag_breakdown"],
            created_at=utcnow(),
        )
        session.add(report)
        await session.commit()
        await session.refresh(report)
        return report

    async def list_reports(
        self, session: AsyncSession, *, limit: int = 20
    ) -> list[DataQualityReport]:
        stmt = (
            select(DataQualityReport)
            .order_by(DataQualityReport.created_at.desc(), DataQualityReport.id.desc())
            .limit(limit)
        )
        result = await session.execute(stmt)
        return list(result.scalars().all())
