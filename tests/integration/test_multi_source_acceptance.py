"""Mandatory Multi-Source Architectural Acceptance & Source Isolation Integration Tests.

Proves that a second completely independent SourceAdapter (MockClassifiedsAdapter) registers
and runs alongside DivarSourceAdapter without modifying the core crawler engine, DB schema,
keyword system, or API contracts.
"""

from __future__ import annotations

import pytest
from sqlalchemy import select

from backend.app.core.config import Settings
from backend.app.crawler.scheduler.worker import CrawlerWorkerManager
from backend.app.database.seed import seed_sources
from backend.app.models.collection_job import CollectionJob
from backend.app.models.listing import Listing
from backend.app.models.listing_keyword import ListingKeyword
from backend.app.repositories.job_repo import JobRepository
from tests.conftest import build_test_registry


@pytest.mark.asyncio
async def test_multi_source_acceptance_dual_adapters_dedup_and_source_identity(
    test_db_factory,
) -> None:
    """Register MockClassifiedsAdapter alongside DivarSourceAdapter and run one multi-keyword job."""
    registry = build_test_registry(include_mock_market=True)
    assert sorted(registry.list_source_ids()) == ["divar", "mock_market"]

    async with test_db_factory() as session:
        await seed_sources(session, registry=registry)

    worker = CrawlerWorkerManager(
        test_db_factory,
        registry=registry,
        settings=Settings(CRAWLER_MIN_DELAY_SEC=2.0),
    )

    # Launch a single multi-source job across BOTH sources and 3 overlapping keywords!
    job_id = await worker.start_job(
        keywords=["iPhone 15", "iPhone", "آیفون ۱۵ پرو"],
        all_enabled_sources=True,
        max_pages=2,
        limit_per_keyword=10,
        request_delay_sec=0.0,
        enforce_min_delay=False,
    )
    await worker.wait_for_job(job_id, timeout=15.0)

    async with test_db_factory() as session:
        job_repo = JobRepository()
        job = await job_repo.get_job(session, job_id)
        assert job is not None
        assert job.status == "completed"
        assert sorted(job.source_ids) == ["divar", "mock_market"]
        # 3 keywords x 2 sources = 6 independent task slices!
        assert len(job.keyword_tasks) == 6
        assert all(t.status == "completed" for t in job.keyword_tasks)

        listings = list((await session.execute(select(Listing))).scalars().all())
        divar_listings = [x for x in listings if x.source_code == "divar"]
        mock_listings = [x for x in listings if x.source_code == "mock_market"]

        # Divar paginated 2 pages -> 6 distinct categories stored once each!
        assert len(divar_listings) == 6
        # MockMarket paginated 2 pages -> 3 distinct ads stored once each!
        assert len(mock_listings) == 3

        # Verify diverse dynamic JSONB attributes preserved across completely different domains
        divar_by_ext = {x.external_id: x for x in divar_listings}
        assert divar_by_ext["elec0001"].attributes["storage"] == "256GB"
        assert divar_by_ext["real0001"].attributes["area"] == 120
        assert divar_by_ext["veh00001"].attributes["gearbox"] == "دنده ای" or "دنده" in str(divar_by_ext["veh00001"].attributes["gearbox"])
        assert divar_by_ext["job00001"].attributes["remote_work"] is True

        mock_by_ext = {x.external_id: x for x in mock_listings}
        assert mock_by_ext["mm_cnc_01"].attributes["axes"] == 3
        assert mock_by_ext["elec0001"].attributes["storage"] == "512GB"

        # CRITICAL MULTI-SOURCE RULE: Same external_id ("elec0001") on Divar & MockMarket
        # MUST be stored as TWO separate source-owned records (source_id + external_id)!
        assert divar_by_ext["elec0001"].id != mock_by_ext["elec0001"].id
        assert divar_by_ext["elec0001"].source_id != mock_by_ext["elec0001"].source_id

        # CRITICAL DEDUP RULE: Same ad appearing in all 3 keyword searches has ONE listing row
        # and THREE keyword associations!
        links_for_divar_iphone = list(
            (
                await session.execute(
                    select(ListingKeyword).where(
                        ListingKeyword.listing_id == divar_by_ext["elec0001"].id
                    )
                )
            )
            .scalars()
            .all()
        )
        assert len(links_for_divar_iphone) == 3

        links_for_mock_iphone = list(
            (
                await session.execute(
                    select(ListingKeyword).where(
                        ListingKeyword.listing_id == mock_by_ext["elec0001"].id
                    )
                )
            )
            .scalars()
            .all()
        )
        assert len(links_for_mock_iphone) == 3


@pytest.mark.asyncio
async def test_source_isolation_when_one_source_is_restricted_other_succeeds(
    test_db_factory,
) -> None:
    """When MockMarket returns HTTP 403/restriction, ONLY MockMarket stops while Divar completes."""
    registry = build_test_registry(include_mock_market=True, mock_market_restrict=True)
    async with test_db_factory() as session:
        await seed_sources(session, registry=registry)

    worker = CrawlerWorkerManager(test_db_factory, registry=registry)
    job_id = await worker.start_job(
        keywords=["iPhone 15"],
        all_enabled_sources=True,
        max_pages=2,
        limit_per_keyword=10,
        request_delay_sec=0.0,
        enforce_min_delay=False,
    )
    await worker.wait_for_job(job_id, timeout=15.0)

    async with test_db_factory() as session:
        job = await JobRepository().get_job(session, job_id)
        assert job is not None
        # Parent job finishes with partial_success (NOT failed) because Divar succeeded cleanly!
        assert job.status == "partial_success"
        by_src = {t.source_code: t for t in job.keyword_tasks}
        assert by_src["divar"].status == "completed"
        assert by_src["divar"].listings_saved == 6
        assert by_src["mock_market"].status == "stopped_restricted"
        assert by_src["mock_market"].listings_saved == 0
