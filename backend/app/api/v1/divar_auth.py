"""Divar account authentication, session management, and bounded contact lookup queue API routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.deps import get_contact_queue_manager, get_divar_auth_service
from backend.app.crawler.scheduler.contact_queue import ContactQueueConfig, ContactQueueManager
from backend.app.database.session import get_db
from backend.app.schemas.divar_auth import (
    ContactQueueActionResponse,
    ContactQueuePreviewResponse,
    ContactQueueRequest,
    ContactQueueStatusResponse,
    DivarAuthActionOut,
    DivarAuthSettingsIn,
    DivarAuthStatusOut,
    DivarOtpConfirmIn,
    DivarOtpRequestIn,
    DivarOtpResendIn,
    DivarTokenImportIn,
)
from backend.app.services.divar_auth_service import DivarAuthService

router = APIRouter(prefix="/divar-auth", tags=["Divar Account & Contacts"])


def _to_queue_config(payload: ContactQueueRequest) -> ContactQueueConfig:
    return ContactQueueConfig(
        mode=payload.mode,
        max_items=payload.max_items,
        delay_sec=payload.delay_sec,
        skip_unavailable=payload.skip_unavailable,
        search=payload.search,
        keyword_id=payload.keyword_id,
        category=payload.category,
        city=payload.city,
        location=payload.location,
        min_price=payload.min_price,
        max_price=payload.max_price,
        is_valid=payload.is_valid,
    )


@router.get("/status", response_model=DivarAuthStatusOut)
async def get_divar_auth_status(
    db: AsyncSession = Depends(get_db),
    service: DivarAuthService = Depends(get_divar_auth_service),
) -> dict:
    """Return non-sensitive Divar session status and daily contact lookup quota."""
    return await service.get_status(db)


@router.post("/otp/request", response_model=DivarAuthActionOut)
async def request_divar_otp(
    payload: DivarOtpRequestIn,
    db: AsyncSession = Depends(get_db),
    service: DivarAuthService = Depends(get_divar_auth_service),
) -> dict:
    """Request a 6-digit Divar v8 login OTP via SMS, CALL, or BALE."""
    return await service.request_otp(db, payload.phone, method=payload.method)


@router.post("/otp/resend", response_model=DivarAuthActionOut)
async def resend_divar_otp(
    payload: DivarOtpResendIn,
    db: AsyncSession = Depends(get_db),
    service: DivarAuthService = Depends(get_divar_auth_service),
) -> dict:
    """Resend the active Divar v8 OTP via SMS, CALL, or BALE."""
    return await service.resend_otp(db, method=payload.method)


@router.post("/otp/confirm", response_model=DivarAuthActionOut)
async def confirm_divar_otp(
    payload: DivarOtpConfirmIn,
    db: AsyncSession = Depends(get_db),
    service: DivarAuthService = Depends(get_divar_auth_service),
) -> dict:
    """Confirm the 6-digit Divar OTP and consume the SuperTokens session."""
    return await service.confirm_otp(db, payload.phone, payload.code, method=payload.method)


@router.post("/token", response_model=DivarAuthActionOut)
async def import_divar_token(
    payload: DivarTokenImportIn,
    db: AsyncSession = Depends(get_db),
    service: DivarAuthService = Depends(get_divar_auth_service),
) -> dict:
    """Connect a Divar account using a browser session JWT, Cookie header, or cURL snippet."""
    return await service.import_token(db, payload.token_input, phone_hint=payload.phone_hint)


@router.patch("/settings", response_model=DivarAuthActionOut)
async def update_divar_auth_settings(
    payload: DivarAuthSettingsIn,
    db: AsyncSession = Depends(get_db),
    service: DivarAuthService = Depends(get_divar_auth_service),
) -> dict:
    """Update the daily contact lookup safety cap (1..200)."""
    return await service.update_settings(db, daily_quota_limit=payload.daily_quota_limit)


@router.post("/logout", response_model=DivarAuthActionOut)
async def logout_divar(
    db: AsyncSession = Depends(get_db),
    service: DivarAuthService = Depends(get_divar_auth_service),
) -> dict:
    """Sign out of the connected Divar account and clear saved tokens."""
    return await service.logout(db)


@router.post("/queue/preview", response_model=ContactQueuePreviewResponse)
async def preview_contact_queue(
    payload: ContactQueueRequest,
    db: AsyncSession = Depends(get_db),
    queue: ContactQueueManager = Depends(get_contact_queue_manager),
) -> dict:
    """Preview matched unfetched Divar listings, effective capped size, and estimated duration."""
    return await queue.preview_queue(db, _to_queue_config(payload))


@router.post(
    "/queue/start",
    response_model=ContactQueueStatusResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def start_contact_queue(
    payload: ContactQueueRequest,
    queue: ContactQueueManager = Depends(get_contact_queue_manager),
) -> dict:
    """Launch a bounded, politely spaced background queue of seller phone lookups."""
    return await queue.start_queue(_to_queue_config(payload))


@router.post("/queue/pause", response_model=ContactQueueActionResponse)
async def pause_contact_queue(
    queue: ContactQueueManager = Depends(get_contact_queue_manager),
) -> dict:
    return queue.pause()


@router.post("/queue/resume", response_model=ContactQueueActionResponse)
async def resume_contact_queue(
    queue: ContactQueueManager = Depends(get_contact_queue_manager),
) -> dict:
    return queue.resume()


@router.post("/queue/stop", response_model=ContactQueueActionResponse)
async def stop_contact_queue(
    queue: ContactQueueManager = Depends(get_contact_queue_manager),
) -> dict:
    return queue.stop()


@router.get("/queue/status", response_model=ContactQueueStatusResponse)
async def get_contact_queue_status(
    db: AsyncSession = Depends(get_db),
    queue: ContactQueueManager = Depends(get_contact_queue_manager),
) -> dict:
    return await queue.get_status(db)
