"""High-level service managing Divar account login, token storage, and rate-limited contact fetching."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Callable, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import Settings, get_settings
from backend.app.core.exceptions import CompliancePolicyError, DomainError, ResourceNotFoundError
from backend.app.crawler.divar_auth_client import (
    DivarAuthContactClient,
    extract_divar_token_from_input,
    inspect_jwt_metadata,
    mask_phone_number,
    mask_token_preview,
    normalize_iran_phone,
)
from backend.app.models.divar_session import DivarSession
from backend.app.repositories.divar_session_repo import DivarSessionRepository
from backend.app.repositories.listing_repo import ListingRepository


def _ensure_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class DivarAuthService:
    """Coordinates authenticated Divar session lifecycle and count-capped contact lookups."""

    # Process-level polite pacing tracker across on-demand & background contact lookups
    _last_contact_fetch_monotonic: float = 0.0

    def __init__(
        self,
        *,
        settings: Optional[Settings] = None,
        client_factory: Optional[Callable[[], DivarAuthContactClient]] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.session_repo = DivarSessionRepository()
        self.listing_repo = ListingRepository()
        self._client_factory = client_factory or (
            lambda: DivarAuthContactClient(timeout_sec=self.settings.CRAWLER_REQUEST_TIMEOUT_SEC)
        )

    @staticmethod
    def serialize_session(record: DivarSession) -> dict:
        """Return safe, non-sensitive session payload (never exposing the raw JWT or refresh token)."""
        now_utc = datetime.now(timezone.utc)
        expires_at = _ensure_utc(record.token_expires_at)
        is_expired = bool(expires_at is not None and expires_at <= now_utc)
        has_token = bool(record.auth_token and record.auth_token.strip())
        has_refresh = bool(record.refresh_token and record.refresh_token.strip())
        has_pending_otp = bool(
            record.pre_auth_session_id
            and record.pre_auth_session_id.strip()
            and record.otp_device_id
            and record.otp_device_id.strip()
        )

        effective_status = record.status
        if has_token and is_expired and not has_refresh and effective_status == "authenticated":
            effective_status = "expired"

        authenticated = bool(
            has_token and effective_status == "authenticated" and (not is_expired or has_refresh)
        )
        quota_limit = max(1, int(record.daily_quota_limit or 200))
        quota_used = max(0, int(record.daily_fetches_used or 0))
        quota_remaining = max(0, quota_limit - quota_used)

        return {
            "authenticated": authenticated,
            "status": effective_status,
            "auth_method": record.auth_method,
            "phone_masked": mask_phone_number(record.phone_number),
            "token_preview": mask_token_preview(record.auth_token),
            "has_device_id": bool(record.device_id),
            "has_pending_otp": has_pending_otp,
            "has_refresh_token": has_refresh,
            "token_expires_at": expires_at,
            "is_token_expired": is_expired,
            "daily_quota_limit": quota_limit,
            "daily_fetches_used": quota_used,
            "daily_quota_remaining": quota_remaining,
            "quota_reset_date": record.quota_reset_date,
            "total_fetches": int(record.total_fetches or 0),
            "last_verified_at": _ensure_utc(record.last_verified_at),
            "last_fetch_at": _ensure_utc(record.last_fetch_at),
            "status_message": record.status_message,
            "updated_at": _ensure_utc(record.updated_at) or now_utc,
        }

    async def get_status(self, session: AsyncSession) -> dict:
        record = await self.session_repo.get_or_create_default(session)
        return self.serialize_session(record)

    async def is_authenticated(self, session: AsyncSession) -> bool:
        status_dict = await self.get_status(session)
        return bool(status_dict["authenticated"])

    async def request_otp(
        self,
        session: AsyncSession,
        phone: str,
        *,
        method: str = "SMS",
    ) -> dict:
        try:
            normalized = normalize_iran_phone(phone)
        except ValueError as exc:
            raise DomainError(str(exc), status_code=422) from exc

        record = await self.session_repo.get_or_create_default(session)
        client = self._client_factory()
        try:
            res = await client.request_otp(normalized, method=method)
        finally:
            await client.close()

        if res.ok:
            record = await self.session_repo.save_pending_otp(
                session,
                record,
                phone_number=normalized,
                status_message=res.message,
                pre_auth_session_id=res.pre_auth_session_id,
                otp_device_id=res.otp_device_id,
            )
        else:
            record = await self.session_repo.record_contact_fetch(
                session,
                record,
                consumed_quota=False,
                new_status=record.status,
                status_message=res.message,
            )

        return {
            "ok": res.ok,
            "status": res.status,
            "message": res.message,
            "session": self.serialize_session(record),
        }

    async def resend_otp(self, session: AsyncSession, *, method: str = "SMS") -> dict:
        record = await self.session_repo.get_or_create_default(session)
        if not record.pre_auth_session_id or not record.otp_device_id:
            raise DomainError(
                "No pending OTP session found. Click 'Send OTP Code' first.",
                status_code=400,
            )

        client = self._client_factory()
        try:
            res = await client.resend_otp(
                pre_auth_session_id=record.pre_auth_session_id,
                otp_device_id=record.otp_device_id,
                method=method,
            )
        finally:
            await client.close()

        record = await self.session_repo.record_contact_fetch(
            session,
            record,
            consumed_quota=False,
            new_status=record.status,
            status_message=res.message,
        )
        return {
            "ok": res.ok,
            "status": res.status,
            "message": res.message,
            "session": self.serialize_session(record),
        }

    async def confirm_otp(
        self,
        session: AsyncSession,
        phone: str,
        code: str,
        *,
        method: str = "SMS",
    ) -> dict:
        try:
            normalized = normalize_iran_phone(phone)
        except ValueError as exc:
            raise DomainError(str(exc), status_code=422) from exc

        record = await self.session_repo.get_or_create_default(session)
        client = self._client_factory()
        try:
            res = await client.confirm_otp(
                normalized,
                code,
                pre_auth_session_id=record.pre_auth_session_id,
                otp_device_id=record.otp_device_id,
                method=method,
            )
        finally:
            await client.close()

        if res.ok and res.auth_token:
            meta = inspect_jwt_metadata(res.auth_token)
            record = await self.session_repo.save_authenticated(
                session,
                record,
                auth_token=res.auth_token,
                refresh_token=res.refresh_token,
                auth_method="otp",
                phone_number=normalized,
                device_id=res.device_id,
                token_expires_at=meta["expires_at"],
                status_message=res.message,
            )
        elif res.status == "expired_code":
            record = await self.session_repo.clear_pending_otp(
                session,
                record,
                status_message=res.message,
            )
        else:
            record = await self.session_repo.record_contact_fetch(
                session,
                record,
                consumed_quota=False,
                new_status=record.status,
                status_message=res.message,
            )

        return {
            "ok": res.ok,
            "status": res.status,
            "message": res.message,
            "session": self.serialize_session(record),
        }

    async def import_token(
        self,
        session: AsyncSession,
        token_input: str,
        *,
        phone_hint: Optional[str] = None,
    ) -> dict:
        try:
            token, device_id = extract_divar_token_from_input(token_input)
        except ValueError as exc:
            raise DomainError(str(exc), status_code=422) from exc

        normalized_phone: Optional[str] = None
        if phone_hint and phone_hint.strip():
            try:
                normalized_phone = normalize_iran_phone(phone_hint)
            except ValueError as exc:
                raise DomainError(str(exc), status_code=422) from exc

        meta = inspect_jwt_metadata(token)
        if meta["is_expired"]:
            raise DomainError(
                "The pasted Divar session token is already expired. Sign in again on divar.ir and copy a fresh token.",
                status_code=422,
            )

        if not normalized_phone and meta.get("phone_claim"):
            normalized_phone = meta["phone_claim"]

        record = await self.session_repo.get_or_create_default(session)
        record = await self.session_repo.save_authenticated(
            session,
            record,
            auth_token=token,
            auth_method="token_import",
            phone_number=normalized_phone,
            device_id=device_id,
            token_expires_at=meta["expires_at"],
            status_message=(
                "Divar browser session token connected. Ready for rate-limited contact lookups."
            ),
        )
        return {
            "ok": True,
            "status": "authenticated",
            "message": "Divar account session connected successfully.",
            "session": self.serialize_session(record),
        }

    async def update_settings(self, session: AsyncSession, *, daily_quota_limit: int) -> dict:
        max_allowed = self.settings.DIVAR_CONTACT_DAILY_QUOTA_MAX
        if daily_quota_limit < 1 or daily_quota_limit > max_allowed:
            raise CompliancePolicyError(
                f"daily_quota_limit must be between 1 and {max_allowed} to protect your Divar account."
            )
        record = await self.session_repo.get_or_create_default(session)
        record = await self.session_repo.update_quota_limit(
            session, record, daily_quota_limit=daily_quota_limit
        )
        return {
            "ok": True,
            "status": record.status,
            "message": f"Daily safety quota updated to {daily_quota_limit} contact lookups/day.",
            "session": self.serialize_session(record),
        }

    async def logout(self, session: AsyncSession) -> dict:
        record = await self.session_repo.get_or_create_default(session)
        record = await self.session_repo.logout(session, record)
        return {
            "ok": True,
            "status": "logged_out",
            "message": "Signed out of Divar account and cleared saved session token.",
            "session": self.serialize_session(record),
        }

    async def _enforce_polite_contact_spacing(self, min_delay_sec: float) -> None:
        effective = max(float(min_delay_sec), self.settings.DIVAR_CONTACT_MIN_DELAY_SEC)
        loop = asyncio.get_running_loop()
        now = loop.time()
        elapsed = now - self.__class__._last_contact_fetch_monotonic
        if self.__class__._last_contact_fetch_monotonic > 0 and elapsed < effective:
            await asyncio.sleep(effective - elapsed)
        self.__class__._last_contact_fetch_monotonic = loop.time()

    async def fetch_contact_for_listing(
        self,
        session: AsyncSession,
        listing_id: int,
        *,
        force_refresh: bool = False,
        min_delay_sec: Optional[float] = None,
        respect_spacing: bool = True,
    ) -> dict:
        """Fetch and persist seller phone number for one Divar listing under strict quota & rate guardrails."""
        listing = await self.listing_repo.get_by_id(session, listing_id)
        if listing is None:
            raise ResourceNotFoundError(f"Listing ID {listing_id} not found.")
        if (listing.source_code or "").lower() != "divar":
            raise DomainError(
                f"Divar seller contact lookup is only supported for Divar listings (this listing is from '{listing.source_code}').",
                status_code=400,
            )

        record = await self.session_repo.get_or_create_default(session)
        quota_limit = max(1, int(record.daily_quota_limit or 200))
        quota_used = max(0, int(record.daily_fetches_used or 0))
        quota_remaining = max(0, quota_limit - quota_used)

        if listing.contact_phone and not force_refresh:
            return {
                "listing_id": listing.id,
                "external_id": listing.external_id,
                "ok": True,
                "contact_status": listing.contact_status or "fetched",
                "contact_phone": listing.contact_phone,
                "contact_fetched_at": _ensure_utc(listing.contact_fetched_at),
                "already_cached": True,
                "message": "Seller phone number already collected (served from database without using quota).",
                "daily_fetches_used": quota_used,
                "daily_quota_limit": quota_limit,
                "daily_quota_remaining": quota_remaining,
            }

        session_info = self.serialize_session(record)
        if not session_info["authenticated"] or not record.auth_token:
            raise DomainError(
                "No active Divar account session. Sign in via the Divar Account screen first.",
                status_code=401,
            )

        if quota_remaining <= 0:
            raise CompliancePolicyError(
                f"Daily contact safety quota reached ({quota_used}/{quota_limit}). "
                "Wait until tomorrow (Tehran time) or adjust your daily safety cap."
            )

        if respect_spacing:
            delay = (
                min_delay_sec
                if min_delay_sec is not None
                else self.settings.DIVAR_CONTACT_DEFAULT_DELAY_SEC
            )
            await self._enforce_polite_contact_spacing(delay)

        client = self._client_factory()
        active_token = record.auth_token
        attempted_refresh = False
        try:
            # Proactively refresh short-lived SuperTokens access JWT if expired and refresh token exists
            if session_info["is_token_expired"] and record.refresh_token:
                attempted_refresh = True
                refresh_res = await client.refresh_session(record.refresh_token)
                if refresh_res.ok and refresh_res.auth_token:
                    meta = inspect_jwt_metadata(refresh_res.auth_token)
                    record = await self.session_repo.update_refreshed_token(
                        session,
                        record,
                        new_token=refresh_res.auth_token,
                        refresh_token=refresh_res.refresh_token,
                        token_expires_at=meta["expires_at"],
                    )
                    active_token = refresh_res.auth_token

            res = await client.fetch_contact_info(
                listing.external_id,
                active_token,
                device_id=record.device_id,
            )

            # Reactive one-time SuperTokens refresh if Divar rejected the access JWT
            if res.status == "auth_required" and not attempted_refresh and record.refresh_token:
                refresh_res = await client.refresh_session(record.refresh_token)
                if refresh_res.ok and refresh_res.auth_token:
                    meta = inspect_jwt_metadata(refresh_res.auth_token)
                    record = await self.session_repo.update_refreshed_token(
                        session,
                        record,
                        new_token=refresh_res.auth_token,
                        refresh_token=refresh_res.refresh_token,
                        token_expires_at=meta["expires_at"],
                    )
                    res = await client.fetch_contact_info(
                        listing.external_id,
                        refresh_res.auth_token,
                        device_id=record.device_id,
                    )
        finally:
            await client.close()

        now_utc = datetime.now(timezone.utc)

        if res.refreshed_token:
            meta = inspect_jwt_metadata(res.refreshed_token)
            record = await self.session_repo.update_refreshed_token(
                session,
                record,
                new_token=res.refreshed_token,
                token_expires_at=meta["expires_at"],
            )

        if res.status == "auth_required":
            record = await self.session_repo.record_contact_fetch(
                session,
                record,
                consumed_quota=False,
                new_status="expired",
                status_message=res.message,
            )
            await self.listing_repo.update_contact_info(
                session,
                listing.id,
                contact_phone=None,
                contact_status="auth_required",
                fetched_at=now_utc,
            )
        elif res.status in ("rate_limited", "captcha_required"):
            record = await self.session_repo.record_contact_fetch(
                session,
                record,
                consumed_quota=False,
                new_status="rate_limited",
                status_message=res.message,
            )
            await self.listing_repo.update_contact_info(
                session,
                listing.id,
                contact_phone=None,
                contact_status=res.status,
                fetched_at=now_utc,
            )
        else:
            consumed = res.status in ("fetched", "chat_only", "hidden", "unavailable")
            record = await self.session_repo.record_contact_fetch(
                session,
                record,
                consumed_quota=consumed,
                status_message=(
                    f"Last contact lookup ({listing.external_id}): {res.status}."
                    if consumed
                    else res.message
                ),
            )
            await self.listing_repo.update_contact_info(
                session,
                listing.id,
                contact_phone=res.phone_number,
                contact_status=res.status,
                fetched_at=now_utc,
            )

        updated_used = max(0, int(record.daily_fetches_used or 0))
        updated_limit = max(1, int(record.daily_quota_limit or 200))
        return {
            "listing_id": listing.id,
            "external_id": listing.external_id,
            "ok": res.ok,
            "contact_status": res.status,
            "contact_phone": res.phone_number,
            "contact_fetched_at": now_utc,
            "already_cached": False,
            "message": res.message,
            "daily_fetches_used": updated_used,
            "daily_quota_limit": updated_limit,
            "daily_quota_remaining": max(0, updated_limit - updated_used),
        }
