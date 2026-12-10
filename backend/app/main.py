"""FastAPI application entrypoint for DivarScope Universal Classifieds Crawler."""

from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.v1.router import api_v1_router
from backend.app.core.config import get_settings
from backend.app.core.exceptions import register_exception_handlers
from backend.app.core.logging import configure_logging, get_logger
from backend.app.crawler.adapters.registry import get_default_source_registry
from backend.app.crawler.scheduler.auto_scheduler import KeywordAutoScheduler
from backend.app.crawler.scheduler.contact_queue import ContactQueueManager
from backend.app.crawler.scheduler.worker import CrawlerWorkerManager
from backend.app.database.seed import seed_sources
from backend.app.database.session import dispose_engine, get_db, get_session_factory, init_engine
from backend.app.services.divar_auth_service import DivarAuthService

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize logging, DB pool, source registry sync, worker manager, and keyword scheduler."""
    configure_logging()
    init_engine()
    settings = get_settings()

    if getattr(app.state, "source_registry", None) is None:
        app.state.source_registry = get_default_source_registry()

    if getattr(app.state, "divar_auth_service", None) is None:
        app.state.divar_auth_service = DivarAuthService(settings=settings)

    if getattr(app.state, "worker_manager", None) is None:
        app.state.worker_manager = CrawlerWorkerManager(
            get_session_factory(),
            registry=app.state.source_registry,
            settings=settings,
            divar_auth_service=app.state.divar_auth_service,
        )

    if getattr(app.state, "contact_queue_manager", None) is None:
        app.state.contact_queue_manager = ContactQueueManager(
            get_session_factory(),
            divar_auth_service=app.state.divar_auth_service,
            settings=settings,
        )

    if getattr(app.state, "auto_scheduler", None) is None:
        app.state.auto_scheduler = KeywordAutoScheduler(
            get_session_factory(),
            app.state.worker_manager,
            tick_interval_sec=settings.SCHEDULER_TICK_INTERVAL_SEC,
        )

    try:
        async with get_session_factory()() as session:
            await seed_sources(session, registry=app.state.source_registry)
    except Exception as exc:
        logger.warning("startup_seed_sources_skipped", error=str(exc))

    if settings.SCHEDULER_ENABLED_ON_STARTUP:
        app.state.auto_scheduler.start()

    logger.info(
        "fastapi_startup_complete",
        registered_sources=app.state.source_registry.list_source_ids(),
    )
    yield

    scheduler: KeywordAutoScheduler | None = getattr(app.state, "auto_scheduler", None)
    if scheduler is not None:
        await scheduler.stop()
    contact_queue: ContactQueueManager | None = getattr(app.state, "contact_queue_manager", None)
    if contact_queue is not None:
        await contact_queue.shutdown()
    worker: CrawlerWorkerManager | None = getattr(app.state, "worker_manager", None)
    if worker is not None:
        await worker.shutdown()
    await dispose_engine()
    logger.info("fastapi_shutdown_complete")


def create_app() -> FastAPI:
    """Application factory creating the configured FastAPI instance."""
    settings = get_settings()
    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        description=(
            "Production-oriented Multi-Source Universal Keyword-Based Classified Ads Collection "
            "Platform with dynamic JSONB attributes, historical snapshots, and CSV/JSON/Parquet exports."
        ),
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    register_exception_handlers(app)
    app.include_router(api_v1_router)

    @app.get("/health", tags=["System"])
    async def health_check(db: AsyncSession = Depends(get_db)) -> dict:
        """Verify API, PostgreSQL database connectivity, worker status, and registered sources."""
        db_ok = False
        try:
            await db.execute(text("SELECT 1"))
            db_ok = True
        except Exception as exc:
            logger.warning("health_db_check_failed", error=str(exc))

        worker: CrawlerWorkerManager | None = getattr(app.state, "worker_manager", None)
        scheduler: KeywordAutoScheduler | None = getattr(app.state, "auto_scheduler", None)
        registry = getattr(app.state, "source_registry", None) or get_default_source_registry()

        return {
            "status": "ok" if db_ok else "degraded",
            "database": "connected" if db_ok else "unavailable",
            "worker_state": worker.get_worker_state() if worker is not None else "idle",
            "active_jobs_count": len(worker.active_job_ids) if worker is not None else 0,
            "scheduler_running": scheduler.is_running if scheduler is not None else False,
            "registered_sources": registry.list_source_ids(),
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "version": settings.APP_VERSION,
        }

    return app


app = create_app()
