"""Aggregate router mounting all v1 REST endpoints behind optional X-API-Key guard."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from backend.app.api.v1 import (
    crawler,
    divar_auth,
    export,
    jobs,
    keywords,
    listings,
    sources,
    statistics,
)
from backend.app.core.security import verify_api_key

api_v1_router = APIRouter(
    prefix="/api/v1",
    dependencies=[Depends(verify_api_key)],
)

api_v1_router.include_router(sources.router)
api_v1_router.include_router(keywords.router)
api_v1_router.include_router(crawler.router)
api_v1_router.include_router(jobs.router)
api_v1_router.include_router(listings.router)
api_v1_router.include_router(statistics.router)
api_v1_router.include_router(export.router)
api_v1_router.include_router(divar_auth.router)
