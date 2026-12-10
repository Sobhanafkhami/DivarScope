"""Shared FastAPI dependencies for DB sessions, worker manager, scheduler, and source registry."""

from __future__ import annotations

from fastapi import Request

from backend.app.crawler.adapters.registry import SourceRegistry, get_default_source_registry
from backend.app.crawler.scheduler.auto_scheduler import KeywordAutoScheduler
from backend.app.crawler.scheduler.contact_queue import ContactQueueManager
from backend.app.crawler.scheduler.worker import CrawlerWorkerManager
from backend.app.services.divar_auth_service import DivarAuthService


def get_worker_manager(request: Request) -> CrawlerWorkerManager:
    return request.app.state.worker_manager


def get_auto_scheduler(request: Request) -> KeywordAutoScheduler:
    return request.app.state.auto_scheduler


def get_source_registry(request: Request) -> SourceRegistry:
    return getattr(request.app.state, "source_registry", None) or get_default_source_registry()


def get_divar_auth_service(request: Request) -> DivarAuthService:
    svc = getattr(request.app.state, "divar_auth_service", None)
    if svc is None:
        svc = DivarAuthService()
        request.app.state.divar_auth_service = svc
    return svc


def get_contact_queue_manager(request: Request) -> ContactQueueManager:
    return request.app.state.contact_queue_manager
