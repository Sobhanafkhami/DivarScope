"""Async REST client communicating exclusively with the FastAPI backend."""

from __future__ import annotations

import os
from typing import Any, Optional

import httpx

from frontend.services.client_config import DEFAULT_API_BASE_URL


class ApiClientError(Exception):
    """Raised when the FastAPI backend returns an HTTP error or is unreachable."""


class ApiClient:
    """Dedicated HTTP client isolating Flet desktop UI from backend/crawler implementation."""

    def __init__(
        self,
        base_url: Optional[str] = None,
        api_key: Optional[str] = None,
        timeout: float = 20.0,
        transport: Optional[httpx.AsyncBaseTransport] = None,
    ) -> None:
        self.base_url = (base_url or os.getenv("API_BASE_URL") or DEFAULT_API_BASE_URL).rstrip("/")
        self.api_key = api_key if api_key is not None else os.getenv("API_KEY", "")
        self.timeout = timeout
        self._transport = transport

    def configure(self, *, base_url: str, api_key: str) -> None:
        self.base_url = (base_url or DEFAULT_API_BASE_URL).strip().rstrip("/")
        self.api_key = (api_key or "").strip()

    def _headers(self) -> dict[str, str]:
        headers = {"Accept": "application/json"}
        if self.api_key:
            headers["X-API-Key"] = self.api_key
        return headers

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: Optional[dict[str, Any]] = None,
        json_body: Optional[dict[str, Any]] = None,
        raw_bytes: bool = False,
    ) -> Any:
        url = f"{self.base_url}{path}"
        clean_params = {
            k: v for k, v in (params or {}).items() if v is not None and v != ""
        }
        try:
            async with httpx.AsyncClient(timeout=self.timeout, transport=self._transport) as client:
                resp = await client.request(
                    method,
                    url,
                    params=clean_params,
                    json=json_body,
                    headers=self._headers(),
                )
        except httpx.RequestError as exc:
            raise ApiClientError(f"Backend unreachable at {self.base_url}: {exc}") from exc

        if resp.status_code >= 400:
            try:
                detail = resp.json().get("detail", resp.text)
            except Exception:
                detail = resp.text
            raise ApiClientError(f"API HTTP {resp.status_code}: {detail}")

        if resp.status_code == 204:
            return None
        if raw_bytes:
            return resp.content, dict(resp.headers)
        return resp.json()

    # System & Health
    async def health(self) -> dict[str, Any]:
        return await self._request("GET", "/health")

    # Sources (Multi-Source Management)
    async def list_sources(self) -> list[dict[str, Any]]:
        return await self._request("GET", "/api/v1/sources")

    async def get_source(self, source_code: str) -> dict[str, Any]:
        return await self._request("GET", f"/api/v1/sources/{source_code}")

    async def update_source(self, source_code: str, payload: dict[str, Any]) -> dict[str, Any]:
        return await self._request("PATCH", f"/api/v1/sources/{source_code}", json_body=payload)

    async def check_source_health(self, source_code: str) -> dict[str, Any]:
        return await self._request("POST", f"/api/v1/sources/{source_code}/healthcheck")

    # Keywords
    async def list_keywords(
        self, *, enabled_only: bool = False, search: Optional[str] = None
    ) -> list[dict[str, Any]]:
        return await self._request(
            "GET",
            "/api/v1/keywords",
            params={"enabled_only": "true" if enabled_only else None, "search": search},
        )

    async def create_keyword(self, payload: dict[str, Any]) -> dict[str, Any]:
        return await self._request("POST", "/api/v1/keywords", json_body=payload)

    async def update_keyword(self, keyword_id: int, payload: dict[str, Any]) -> dict[str, Any]:
        return await self._request("PATCH", f"/api/v1/keywords/{keyword_id}", json_body=payload)

    async def delete_keyword(self, keyword_id: int) -> None:
        await self._request("DELETE", f"/api/v1/keywords/{keyword_id}")

    # Crawler & Scheduler Control
    async def start_crawler(self, payload: dict[str, Any]) -> dict[str, Any]:
        return await self._request("POST", "/api/v1/crawler/start", json_body=payload)

    async def pause_crawler(self, job_id: Optional[str] = None) -> dict[str, Any]:
        body = {"job_id": job_id} if job_id else None
        return await self._request("POST", "/api/v1/crawler/pause", json_body=body)

    async def resume_crawler(self, job_id: Optional[str] = None) -> dict[str, Any]:
        body = {"job_id": job_id} if job_id else None
        return await self._request("POST", "/api/v1/crawler/resume", json_body=body)

    async def stop_crawler(self, job_id: Optional[str] = None) -> dict[str, Any]:
        body = {"job_id": job_id} if job_id else None
        return await self._request("POST", "/api/v1/crawler/stop", json_body=body)

    async def get_crawler_status(self) -> dict[str, Any]:
        return await self._request("GET", "/api/v1/crawler/status")

    async def start_scheduler(self) -> dict[str, Any]:
        return await self._request("POST", "/api/v1/crawler/scheduler/start")

    async def stop_scheduler(self) -> dict[str, Any]:
        return await self._request("POST", "/api/v1/crawler/scheduler/stop")

    # Jobs & Logs
    async def list_jobs(self, *, status: Optional[str] = None, limit: int = 30) -> list[dict[str, Any]]:
        return await self._request("GET", "/api/v1/jobs", params={"status": status, "limit": limit})

    async def get_job(self, job_id: str) -> dict[str, Any]:
        return await self._request("GET", f"/api/v1/jobs/{job_id}")

    async def get_job_logs(
        self, job_id: str, *, level: Optional[str] = None, limit: int = 200
    ) -> list[dict[str, Any]]:
        return await self._request(
            "GET", f"/api/v1/jobs/{job_id}/logs", params={"level": level, "limit": limit}
        )

    # Listings & History
    async def list_listings(self, **filters: Any) -> dict[str, Any]:
        return await self._request("GET", "/api/v1/listings", params=filters)

    async def get_listing_detail(self, listing_id: int) -> dict[str, Any]:
        return await self._request("GET", f"/api/v1/listings/{listing_id}")

    async def get_listing_history(self, listing_id: int) -> list[dict[str, Any]]:
        return await self._request("GET", f"/api/v1/listings/{listing_id}/history")

    async def list_recent_changes(self, limit: int = 50) -> list[dict[str, Any]]:
        return await self._request("GET", "/api/v1/listings/changes/recent", params={"limit": limit})

    async def fetch_listing_contact(
        self, listing_id: int, *, force_refresh: bool = False
    ) -> dict[str, Any]:
        return await self._request(
            "POST",
            f"/api/v1/listings/{listing_id}/fetch-contact",
            params={"force_refresh": "true" if force_refresh else "false"},
        )

    # Divar Account Auth & Bounded Contact Lookup Queue
    async def get_divar_auth_status(self) -> dict[str, Any]:
        return await self._request("GET", "/api/v1/divar-auth/status")

    async def request_divar_otp(self, phone: str, *, method: str = "SMS") -> dict[str, Any]:
        return await self._request(
            "POST",
            "/api/v1/divar-auth/otp/request",
            json_body={"phone": phone, "method": method},
        )

    async def resend_divar_otp(self, *, method: str = "SMS") -> dict[str, Any]:
        return await self._request(
            "POST",
            "/api/v1/divar-auth/otp/resend",
            json_body={"method": method},
        )

    async def confirm_divar_otp(
        self, phone: str, code: str, *, method: str = "SMS"
    ) -> dict[str, Any]:
        return await self._request(
            "POST",
            "/api/v1/divar-auth/otp/confirm",
            json_body={"phone": phone, "code": code, "method": method},
        )

    async def import_divar_token(
        self, token_input: str, *, phone_hint: Optional[str] = None
    ) -> dict[str, Any]:
        body: dict[str, Any] = {"token_input": token_input}
        if phone_hint:
            body["phone_hint"] = phone_hint
        return await self._request("POST", "/api/v1/divar-auth/token", json_body=body)

    async def update_divar_auth_settings(self, *, daily_quota_limit: int) -> dict[str, Any]:
        return await self._request(
            "PATCH",
            "/api/v1/divar-auth/settings",
            json_body={"daily_quota_limit": daily_quota_limit},
        )

    async def logout_divar(self) -> dict[str, Any]:
        return await self._request("POST", "/api/v1/divar-auth/logout")

    async def preview_contact_queue(self, payload: dict[str, Any]) -> dict[str, Any]:
        return await self._request("POST", "/api/v1/divar-auth/queue/preview", json_body=payload)

    async def start_contact_queue(self, payload: dict[str, Any]) -> dict[str, Any]:
        return await self._request("POST", "/api/v1/divar-auth/queue/start", json_body=payload)

    async def pause_contact_queue(self) -> dict[str, Any]:
        return await self._request("POST", "/api/v1/divar-auth/queue/pause")

    async def resume_contact_queue(self) -> dict[str, Any]:
        return await self._request("POST", "/api/v1/divar-auth/queue/resume")

    async def stop_contact_queue(self) -> dict[str, Any]:
        return await self._request("POST", "/api/v1/divar-auth/queue/stop")

    async def get_contact_queue_status(self) -> dict[str, Any]:
        return await self._request("GET", "/api/v1/divar-auth/queue/status")

    # Statistics & Data Quality
    async def get_statistics(self) -> dict[str, Any]:
        return await self._request("GET", "/api/v1/statistics")

    async def get_keyword_statistics(self) -> list[dict[str, Any]]:
        return await self._request("GET", "/api/v1/statistics/keywords")

    async def get_category_statistics(self) -> list[dict[str, Any]]:
        return await self._request("GET", "/api/v1/statistics/categories")

    async def get_data_quality(
        self, *, quality_flag: Optional[str] = None, source_code: Optional[str] = None
    ) -> dict[str, Any]:
        return await self._request(
            "GET",
            "/api/v1/quality",
            params={"quality_flag": quality_flag, "source_code": source_code},
        )

    # Export
    async def preview_export(self, **params: Any) -> dict[str, Any]:
        return await self._request("GET", "/api/v1/export/preview", params=params)

    async def download_export(self, payload: dict[str, Any]) -> tuple[bytes, dict[str, str]]:
        return await self._request("POST", "/api/v1/export", json_body=payload, raw_bytes=True)
