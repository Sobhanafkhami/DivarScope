"""Shared pytest fixtures: async SQLite DB, offline Divar MockTransport, and second MockClassifiedsAdapter."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncGenerator
from pathlib import Path
from typing import Any, Optional

import httpx
import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend.app.core.config import Settings
from backend.app.crawler.adapters.base import (
    AccessRestrictedError,
    DiscoveredListingRef,
    PaginationCursor,
    RawListingData,
    SearchPageResult,
    SearchRequest,
    SourceAdapter,
    SourceCapabilities,
    SourceHealthResult,
    SourceMetadata,
)
from backend.app.crawler.adapters.divar import DivarSourceAdapter
from backend.app.crawler.adapters.registry import SourceRegistry
from backend.app.crawler.scheduler.auto_scheduler import KeywordAutoScheduler
from backend.app.crawler.scheduler.contact_queue import ContactQueueManager
from backend.app.crawler.scheduler.worker import CrawlerWorkerManager
from backend.app.database.base import Base
from backend.app.database.seed import seed_sources
from backend.app.database.session import get_db
from backend.app.main import create_app
from backend.app.services.divar_auth_service import DivarAuthService

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures" / "divar"


def load_divar_fixture_json(filename: str) -> dict[str, Any]:
    return json.loads((FIXTURES_DIR / filename).read_text(encoding="utf-8"))


def build_divar_mock_client(
    *,
    price_override: Optional[dict[str, str]] = None,
    restrict_all: bool = False,
    artificial_delay_sec: float = 0.0,
) -> httpx.AsyncClient:
    """Create a deterministic offline httpx.AsyncClient backed by Divar JSON/HTML fixtures."""
    p1 = load_divar_fixture_json("search_page_1.json")
    p2 = load_divar_fixture_json("search_page_2.json")
    details = {
        tok: load_divar_fixture_json(f"detail_{tok}.json")
        for tok in ("elec0001", "veh00001", "real0001", "job00001", "furn0001", "serv0001")
    }

    async def handler(request: httpx.Request) -> httpx.Response:
        if artificial_delay_sec > 0:
            await asyncio.sleep(artificial_delay_sec)
        url = str(request.url)
        if url.endswith("/robots.txt"):
            if "api.divar.ir" in url:
                return httpx.Response(200, text="User-agent: *\nAllow: /\n")
            return httpx.Response(
                200,
                text="User-agent: *\nDisallow: /my-divar/*\nDisallow: /new\nDisallow: /s/*/*?*q=*\nDisallow: /adminbot\n",
            )

        if restrict_all:
            return httpx.Response(429, text="Too Many Requests")

        if "/v8/postlist/w/search" in url:
            body = json.loads(request.content.decode("utf-8"))
            pag = body.get("pagination_data")
            if pag and pag.get("page") == 1:
                return httpx.Response(200, json=p2)
            return httpx.Response(200, json=p1)

        if "/v8/posts-v2/web/" in url:
            tok = url.rsplit("/", 1)[-1]
            if tok not in details:
                return httpx.Response(404, json={"error": "not_found"})
            doc = json.loads(json.dumps(details[tok]))  # deep copy
            if price_override and tok in price_override:
                for sec in doc.get("sections", []):
                    if sec.get("section_name") == "LIST_DATA":
                        for w in sec.get("widgets", []):
                            wdata = w.get("data") or {}
                            if wdata.get("title") in {"قیمت", "قیمت کل", "حقوق ماهانه"}:
                                wdata["value"] = price_override[tok]
            return httpx.Response(200, json=doc)

        return httpx.Response(404, text="Not Found")

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


class MockClassifiedsAdapter(SourceAdapter):
    """Second completely independent SourceAdapter proving true Multi-Source Architecture.

    Implements keyword search, 2-page pagination, dynamic attributes across multiple categories,
    normalization, healthcheck, and optional simulated restriction mode for Source Isolation tests.
    """

    metadata = SourceMetadata(
        source_id="mock_market",
        display_name="MockMarket Classifieds",
        base_url="https://mockmarket.example",
        capabilities=SourceCapabilities(
            keyword_search=True,
            pagination=True,
            detail_extraction=True,
            city_filtering=True,
            supports_json_api=True,
            supports_html_ssr=False,
        ),
        default_config={"request_delay_sec": 0.0, "restrict_mode": False},
        is_enabled_default=True,
    )

    CATALOG: list[dict[str, Any]] = [
        {
            "id": "elec0001",  # Intentionally same external_id as Divar to prove source_id isolation!
            "title": "iPhone 15 Pro Max 512GB Titanium",
            "category": "Electronics",
            "subcategory": "Smartphones",
            "city": "تهران",
            "location": "پاسداران",
            "price_raw": "96,000,000 تومان",
            "attributes": {"brand": "Apple", "model": "iPhone 15 Pro Max", "storage": "512GB", "condition": "New"},
            "description": "Brand new sealed iPhone 15 Pro Max on MockMarket.",
        },
        {
            "id": "mm_cnc_01",
            "title": "دستگاه CNC سه محور صنعتی",
            "category": "Industrial",
            "subcategory": "Machinery",
            "city": "اصفهان",
            "location": "شهرک صنعتی جی",
            "price_raw": "480,000,000 تومان",
            "attributes": {"axes": 3, "power_kw": 7.5, "warranty": True},
            "description": "دستگاه CNC دقیق آماده تحویل.",
        },
        {
            "id": "mm_cam_01",
            "title": "دوربین کانن EOS R6 Mark II",
            "category": "Electronics",
            "subcategory": "Cameras",
            "city": "تهران",
            "location": "جمهوری",
            "price_raw": "145,000,000 تومان",
            "attributes": {"brand": "Canon", "sensor": "Full Frame", "condition": "Used"},
            "description": "دوربین کانن با لنز ۲۴-۱۰۵.",
        },
    ]

    async def search_keyword(
        self,
        request: SearchRequest,
        cursor: Optional[PaginationCursor] = None,
    ) -> SearchPageResult:
        if self.config.get("restrict_mode"):
            raise AccessRestrictedError("Simulated HTTP 403 restriction on MockMarket.")
        page_num = cursor.page_number if cursor else 1
        page_size = 2
        start = (page_num - 1) * page_size
        slice_items = self.CATALOG[start : start + page_size]
        refs = [
            DiscoveredListingRef(
                external_id=item["id"],
                canonical_url=f"https://mockmarket.example/ad/{item['id']}",
                source_code=self.source_id,
                title=item["title"],
                price_raw=item["price_raw"],
                city=item["city"],
                location=item["location"],
            )
            for item in slice_items
        ]
        has_next = (start + page_size) < len(self.CATALOG)
        return SearchPageResult(
            page_number=page_num,
            page_url=f"https://mockmarket.example/search?q={request.keyword}&page={page_num}",
            refs=refs,
            has_next_page=has_next,
            next_cursor=PaginationCursor(page_number=page_num + 1) if has_next else None,
            request_status="200 OK",
        )

    async def fetch_listing_detail(
        self,
        ref: DiscoveredListingRef,
        request: SearchRequest,
    ) -> RawListingData:
        if self.config.get("restrict_mode"):
            raise AccessRestrictedError("Simulated HTTP 429 restriction on MockMarket detail.")
        item = next(x for x in self.CATALOG if x["id"] == ref.external_id)
        return RawListingData(
            source_code=self.source_id,
            external_id=item["id"],
            canonical_url=ref.canonical_url,
            title=item["title"],
            description=item["description"],
            price_raw=item["price_raw"],
            category=item["category"],
            subcategory=item["subcategory"],
            city=item["city"],
            location=item["location"],
            attributes=dict(item["attributes"]),
            seller_type="business",
            status="active",
            raw_payload={"mock_source": True, "item": item},
        )

    async def healthcheck(self) -> SourceHealthResult:
        if self.config.get("restrict_mode"):
            return SourceHealthResult(
                source_id=self.source_id,
                healthy=False,
                status="restricted",
                latency_ms=1.0,
                message="Simulated restricted state.",
            )
        return SourceHealthResult(
            source_id=self.source_id,
            healthy=True,
            status="healthy",
            latency_ms=1.2,
            message="MockMarket online.",
        )


def build_test_registry(
    *,
    divar_price_override: Optional[dict[str, str]] = None,
    divar_restrict: bool = False,
    divar_delay_sec: float = 0.0,
    include_mock_market: bool = True,
    mock_market_restrict: bool = False,
) -> SourceRegistry:
    """Create an isolated SourceRegistry wired to offline fixtures and optional MockClassifiedsAdapter."""
    reg = SourceRegistry()

    def _divar_factory(cfg: Optional[dict[str, Any]]) -> DivarSourceAdapter:
        merged = dict(cfg or {})
        merged["min_delay_sec"] = 0.0
        merged["request_delay_sec"] = 0.0
        merged["_mock_zero_delay"] = True
        client = build_divar_mock_client(
            price_override=divar_price_override,
            restrict_all=divar_restrict,
            artificial_delay_sec=divar_delay_sec,
        )
        return DivarSourceAdapter(config=merged, client=client)

    reg.register(DivarSourceAdapter, factory=_divar_factory)

    if include_mock_market:
        def _mock_factory(cfg: Optional[dict[str, Any]]) -> MockClassifiedsAdapter:
            merged = dict(cfg or {})
            if mock_market_restrict:
                merged["restrict_mode"] = True
            return MockClassifiedsAdapter(config=merged)

        reg.register(MockClassifiedsAdapter, factory=_mock_factory)
    return reg


@pytest_asyncio.fixture
async def test_db_factory() -> AsyncGenerator[async_sessionmaker[AsyncSession], None]:
    """Fresh SQLite async in-memory DB with all universal tables created."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(
        bind=engine, class_=AsyncSession, expire_on_commit=False, autoflush=False
    )
    yield factory
    await engine.dispose()


@pytest_asyncio.fixture
async def api_client(
    test_db_factory: async_sessionmaker[AsyncSession],
) -> AsyncGenerator[tuple[httpx.AsyncClient, CrawlerWorkerManager, SourceRegistry], None]:
    """Async HTTPX client wired to FastAPI + in-memory DB + offline multi-source registry."""
    registry = build_test_registry(include_mock_market=True)
    async with test_db_factory() as session:
        await seed_sources(session, registry=registry)

    app = create_app()
    test_settings = Settings(CRAWLER_MIN_DELAY_SEC=2.0, CRAWLER_DEFAULT_DELAY_SEC=2.5)
    auth_service = DivarAuthService(settings=test_settings)
    worker = CrawlerWorkerManager(
        test_db_factory,
        registry=registry,
        settings=test_settings,
        divar_auth_service=auth_service,
    )
    contact_queue = ContactQueueManager(
        test_db_factory,
        divar_auth_service=auth_service,
        settings=test_settings,
    )
    scheduler = KeywordAutoScheduler(test_db_factory, worker, tick_interval_sec=60.0)
    app.state.source_registry = registry
    app.state.divar_auth_service = auth_service
    app.state.worker_manager = worker
    app.state.contact_queue_manager = contact_queue
    app.state.auto_scheduler = scheduler

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        async with test_db_factory() as session:
            try:
                yield session
            except Exception:
                await session.rollback()
                raise

    app.dependency_overrides[get_db] = override_get_db
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client, worker, registry

    await scheduler.stop()
    await contact_queue.shutdown()
    await worker.shutdown()
