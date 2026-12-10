"""Shared FastAPI dependencies for DB sessions, worker manager, scheduler, and source registry."""

from __future__ import annotations

from fastapi import Request

from backend.app.crawler.adapters.registry import SourceRegistry, get_default_source_registry
from backend.app.crawler.scheduler.auto_scheduler import KeywordAutoScheduler
from backend.app.crawler.scheduler.worker import CrawlerWorkerManager


def get_worker_manager(request: Request) -> CrawlerWorkerManager:
    return request.app.state.worker_manager


def get_auto_scheduler(request: Request) -> KeywordAutoScheduler:
    return request.app.state.auto_scheduler


def get_source_registry(request: Request) -> SourceRegistry:
    return getattr(request.app.state, "source_registry", None) or get_default_source_registry()
