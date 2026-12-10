"""Repository managing persisted DivarSession state and Asia/Tehran daily quota accounting."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import get_settings
from backend.app.models.divar_session import DivarSession

DEFAULT_ACCOUNT_LABEL = "default"


def _tehran_today_str(now_utc: Optional[datetime] = None) -> str:
    now = now_utc or datetime.now(timezone.utc)
    try:
        tz = ZoneInfo("Asia/Tehran")
        return now.astimezone(tz).strftime("%Y-%m-%d")
    except Exception:
        return now.strftime("%Y-%m-%d")


class DivarSessionRepository:
    """CRUD and daily safety quota tracking for the persisted Divar account session."""

    async def get_or_create_default(self, session: AsyncSession) -> DivarSession:
        stmt = select(DivarSession).where(DivarSession.account_label == DEFAULT_ACCOUNT_LABEL)
        record = (await session.execute(stmt)).scalar_one_or_none()
        today = _tehran_today_str()
        if record is None:
            cfg = get_settings()
            record = DivarSession(
                account_label=DEFAULT_ACCOUNT_LABEL,
                auth_method="otp",
                status="logged_out",
                daily_quota_limit=cfg.DIVAR_CONTACT_DAILY_QUOTA_DEFAULT,
                daily_fetches_used=0,
                quota_reset_date=today,
                total_fetches=0,
                updated_at=datetime.now(timezone.utc),
            )
            session.add(record)
            await session.commit()
            await session.refresh(record)
            return record

        if record.quota_reset_date != today:
            record.quota_reset_date = today
            record.daily_fetches_used = 0
            if record.status == "rate_limited" and record.auth_token:
                record.status = "authenticated"
                record.status_message = "Daily quota reset for new day."
            record.updated_at = datetime.now(timezone.utc)
            await session.commit()
            await session.refresh(record)
        return record

    async def save_pending_otp(
        self,
        session: AsyncSession,
        record: DivarSession,
        *,
        phone_number: str,
        status_message: str,
        pre_auth_session_id: Optional[str] = None,
        otp_device_id: Optional[str] = None,
    ) -> DivarSession:
        record.phone_number = phone_number
        record.auth_method = "otp"
        record.pre_auth_session_id = pre_auth_session_id
        record.otp_device_id = otp_device_id
        if not record.auth_token:
            record.status = "pending_otp"
        record.status_message = status_message
        record.updated_at = datetime.now(timezone.utc)
        await session.commit()
        await session.refresh(record)
        return record

    async def clear_pending_otp(
        self,
        session: AsyncSession,
        record: DivarSession,
        *,
        status_message: Optional[str] = None,
    ) -> DivarSession:
        record.pre_auth_session_id = None
        record.otp_device_id = None
        if not record.auth_token and record.status == "pending_otp":
            record.status = "logged_out"
        if status_message is not None:
            record.status_message = status_message
        record.updated_at = datetime.now(timezone.utc)
        await session.commit()
        await session.refresh(record)
        return record

    async def save_authenticated(
        self,
        session: AsyncSession,
        record: DivarSession,
        *,
        auth_token: str,
        auth_method: str,
        refresh_token: Optional[str] = None,
        phone_number: Optional[str] = None,
        device_id: Optional[str] = None,
        token_expires_at: Optional[datetime] = None,
        status_message: Optional[str] = None,
    ) -> DivarSession:
        now = datetime.now(timezone.utc)
        record.auth_token = auth_token
        record.refresh_token = refresh_token
        record.auth_method = auth_method
        record.pre_auth_session_id = None
        record.otp_device_id = None
        if phone_number:
            record.phone_number = phone_number
        if device_id is not None:
            record.device_id = device_id
        record.token_expires_at = token_expires_at
        record.status = "authenticated"
        record.status_message = status_message or "Connected to Divar account."
        record.last_verified_at = now
        record.updated_at = now
        await session.commit()
        await session.refresh(record)
        return record

    async def update_refreshed_token(
        self,
        session: AsyncSession,
        record: DivarSession,
        *,
        new_token: str,
        refresh_token: Optional[str] = None,
        token_expires_at: Optional[datetime] = None,
    ) -> DivarSession:
        now = datetime.now(timezone.utc)
        record.auth_token = new_token
        if refresh_token is not None:
            record.refresh_token = refresh_token
        if token_expires_at is not None:
            record.token_expires_at = token_expires_at
        record.status = "authenticated"
        record.last_verified_at = now
        record.updated_at = now
        await session.commit()
        await session.refresh(record)
        return record

    async def record_contact_fetch(
        self,
        session: AsyncSession,
        record: DivarSession,
        *,
        consumed_quota: bool = True,
        new_status: Optional[str] = None,
        status_message: Optional[str] = None,
    ) -> DivarSession:
        now = datetime.now(timezone.utc)
        today = _tehran_today_str(now)
        if record.quota_reset_date != today:
            record.quota_reset_date = today
            record.daily_fetches_used = 0
        if consumed_quota:
            record.daily_fetches_used = int(record.daily_fetches_used or 0) + 1
            record.total_fetches = int(record.total_fetches or 0) + 1
            record.last_fetch_at = now
        if new_status is not None:
            record.status = new_status
        if status_message is not None:
            record.status_message = status_message
        record.updated_at = now
        await session.commit()
        await session.refresh(record)
        return record

    async def update_quota_limit(
        self,
        session: AsyncSession,
        record: DivarSession,
        *,
        daily_quota_limit: int,
    ) -> DivarSession:
        record.daily_quota_limit = daily_quota_limit
        record.updated_at = datetime.now(timezone.utc)
        await session.commit()
        await session.refresh(record)
        return record

    async def logout(self, session: AsyncSession, record: DivarSession) -> DivarSession:
        now = datetime.now(timezone.utc)
        record.auth_token = None
        record.refresh_token = None
        record.device_id = None
        record.pre_auth_session_id = None
        record.otp_device_id = None
        record.token_expires_at = None
        record.status = "logged_out"
        record.status_message = "Signed out of Divar account."
        record.updated_at = now
        await session.commit()
        await session.refresh(record)
        return record
