"""Integration tests for Divar OTP/Token auth, single-listing contact lookup, universal contact queue, and opt-in export."""

from __future__ import annotations

import base64
import json
import time
from typing import Any

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.app.core.config import Settings
from backend.app.crawler.divar_auth_client import DivarAuthContactClient
from backend.app.crawler.scheduler.contact_queue import ContactQueueConfig, ContactQueueManager
from backend.app.crawler.scheduler.worker import CrawlerWorkerManager
from backend.app.database.seed import seed_sources
from backend.app.database.session import get_db
from backend.app.main import create_app
from backend.app.services.divar_auth_service import DivarAuthService
from tests.conftest import build_test_registry


def _make_jwt(exp_offset_sec: int = 3600, phone: str = "09123456789") -> str:
    hdr = base64.urlsafe_b64encode(json.dumps({"alg": "HS256"}).encode()).decode().rstrip("=")
    payload = base64.urlsafe_b64encode(
        json.dumps({"sub": "u1", "phone": phone, "exp": int(time.time()) + exp_offset_sec}).encode()
    ).decode().rstrip("=")
    sig = base64.urlsafe_b64encode(b"test-sig-12345678").decode().rstrip("=")
    return f"{hdr}.{payload}.{sig}"


def _build_mock_auth_client(
    *,
    contact_responses: dict[str, tuple[int, dict[str, Any] | str]],
    access_jwt: str,
    refresh_jwt: str = "refresh-token-value-1234567890abcdef",
    refreshed_access_jwt: str | None = None,
) -> DivarAuthContactClient:
    """Offline MockTransport covering Divar v8 OTP, SuperTokens consume/refresh, and contact_info_v2."""
    calls: dict[str, int] = {"refresh": 0}

    async def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "/v8/auth/open-initiate-page" in url:
            body = json.loads(request.content.decode("utf-8"))
            page_num = body["specification"]["page"]
            if page_num == 1:
                return httpx.Response(
                    200,
                    json={
                        "page": {
                            "widget_list": [
                                {"widget_type": "I_OTP_ROW", "data": {"length": 6}},
                                {
                                    "widget_type": "I_HIDDEN_ROW",
                                    "data": {"string_field": {"key": "pre_auth_session_id", "default": "pre_sess_01"}},
                                },
                                {
                                    "widget_type": "I_HIDDEN_ROW",
                                    "data": {"string_field": {"key": "device_id", "default": "dev_otp_01"}},
                                },
                            ]
                        }
                    },
                )
            # Page 2 confirm
            code = body["specification"]["data"]["data"]["code"]["str"]["value"]
            if code != "123456":
                return httpx.Response(
                    200,
                    json={"type": "FORM_ERROR", "message": {"title": "کد تایید اشتباه است"}},
                )
            return httpx.Response(
                200,
                json={
                    "action": {
                        "type": "COMPLETE_OTP_AUTHENTICATION",
                        "payload": {
                            "code": "123456",
                            "super_token_payload": {
                                "device_id": "dev_otp_01",
                                "pre_auth_session_id": "pre_sess_01",
                            },
                        },
                    }
                },
            )

        if "/v8/auth/send-code" in url:
            return httpx.Response(200, json={"toast_message": "کد تایید مجدداً ارسال شد."})

        if "/v8/authenticate/signinup/code/consume" in url:
            return httpx.Response(
                200,
                json={"status": "OK"},
                headers=[
                    ("set-cookie", f"sAccessToken={access_jwt}; Path=/; HttpOnly"),
                    ("set-cookie", f"sRefreshToken={refresh_jwt}; Path=/; HttpOnly"),
                    ("set-cookie", "did=divar-did-99; Path=/"),
                ],
            )

        if "/v8/authenticate/session/refresh" in url:
            calls["refresh"] += 1
            new_tok = refreshed_access_jwt or _make_jwt(7200)
            return httpx.Response(
                200,
                json={"status": "OK"},
                headers=[
                    ("set-cookie", f"sAccessToken={new_tok}; Path=/; HttpOnly"),
                    ("set-cookie", f"sRefreshToken={refresh_jwt}; Path=/; HttpOnly"),
                ],
            )

        if "/v8/postcontact/web/contact_info_v2/" in url:
            ext_id = url.rsplit("/", 1)[-1]
            auth_hdr = request.headers.get("Authorization", "")
            # Simulate reactive refresh trigger if caller passed expired token
            if "EXPIRED_TRIGGER" in auth_hdr and calls["refresh"] == 0:
                return httpx.Response(401, json={"error": "unauthorized"})
            if ext_id in contact_responses:
                status_code, payload = contact_responses[ext_id]
                if isinstance(payload, str):
                    return httpx.Response(status_code, text=payload)
                return httpx.Response(status_code, json=payload)
            return httpx.Response(
                200,
                json={
                    "widget_list": [
                        {
                            "widget_type": "UNEXPANDABLE_ROW",
                            "data": {"title": "شماره موبایل", "value": "09121112233"},
                        }
                    ]
                },
            )

        return httpx.Response(404, text="Not Found")

    return DivarAuthContactClient(client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))


@pytest.mark.asyncio
async def test_divar_otp_flow_single_fetch_queue_and_export(
    test_db_factory: async_sessionmaker[AsyncSession],
) -> None:
    """Full end-to-end test: OTP login -> crawl -> fetch-contact (with cache) -> universal queue -> opt-in export."""
    access_jwt = _make_jwt(3600)
    contact_map: dict[str, tuple[int, dict[str, Any] | str]] = {
        "elec0001": (
            200,
            {"widget_list": [{"data": {"title": "شماره تماس", "value": "۰۹۱۲-۳۳۳-۴۴۵۵"}}]},
        ),
        "veh00001": (
            200,
            {"widget_list": [{"data": {"text": "امکان تماس تلفنی وجود ندارد، فقط چت"}}]},
        ),
        "real0001": (
            200,
            {"widget_list": [{"data": {"title": "شماره موبایل", "value": "09351112233"}}]},
        ),
    }

    test_settings = Settings(CRAWLER_MIN_DELAY_SEC=2.0, CRAWLER_DEFAULT_DELAY_SEC=2.5)
    auth_service = DivarAuthService(
        settings=test_settings,
        client_factory=lambda: _build_mock_auth_client(
            contact_responses=contact_map, access_jwt=access_jwt
        ),
    )
    registry = build_test_registry(include_mock_market=True)
    async with test_db_factory() as session:
        await seed_sources(session, registry=registry)

    worker = CrawlerWorkerManager(
        test_db_factory,
        registry=registry,
        settings=test_settings,
        divar_auth_service=auth_service,
    )
    queue_mgr = ContactQueueManager(
        test_db_factory,
        divar_auth_service=auth_service,
        settings=test_settings,
    )

    app = create_app()
    app.state.source_registry = registry
    app.state.divar_auth_service = auth_service
    app.state.worker_manager = worker
    app.state.contact_queue_manager = queue_mgr

    async def override_get_db():
        async with test_db_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        # 1. Initially logged out
        st0 = await client.get("/api/v1/divar-auth/status")
        assert st0.status_code == 200
        assert st0.json()["authenticated"] is False
        assert st0.json()["daily_quota_limit"] == 200
        assert st0.json()["daily_quota_remaining"] == 200

        # 2. Request OTP -> Resend -> Wrong code -> Valid code
        r_req = await client.post(
            "/api/v1/divar-auth/otp/request", json={"phone": "۰۹۱۲۳۴۵۶۷۸۹", "method": "SMS"}
        )
        assert r_req.status_code == 200
        assert r_req.json()["ok"] is True
        assert r_req.json()["session"]["has_pending_otp"] is True

        r_res = await client.post("/api/v1/divar-auth/otp/resend", json={"method": "CALL"})
        assert r_res.status_code == 200 and r_res.json()["ok"] is True

        r_bad = await client.post(
            "/api/v1/divar-auth/otp/confirm",
            json={"phone": "09123456789", "code": "000000", "method": "SMS"},
        )
        assert r_bad.status_code == 200
        assert r_bad.json()["ok"] is False
        assert r_bad.json()["status"] == "invalid_code"

        r_ok = await client.post(
            "/api/v1/divar-auth/otp/confirm",
            json={"phone": "09123456789", "code": "123456", "method": "SMS"},
        )
        assert r_ok.status_code == 200
        body_ok = r_ok.json()
        assert body_ok["ok"] is True
        assert body_ok["session"]["authenticated"] is True
        assert body_ok["session"]["has_refresh_token"] is True
        assert body_ok["session"]["phone_masked"] == "0912***6789"
        # Raw JWT must NEVER be leaked in status payload
        assert access_jwt not in json.dumps(body_ok)

        # 3. Update daily safety quota (1..200) and reject out-of-bounds
        r_q_bad = await client.patch("/api/v1/divar-auth/settings", json={"daily_quota_limit": 999})
        assert r_q_bad.status_code == 422
        r_q_ok = await client.patch("/api/v1/divar-auth/settings", json={"daily_quota_limit": 20})
        assert r_q_ok.status_code == 200
        assert r_q_ok.json()["session"]["daily_quota_limit"] == 20

        # 4. Run a multi-source crawl (Divar + MockMarket) to populate listings
        jid = await worker.start_job(
            keywords=["آیفون"],
            all_enabled_sources=True,
            max_pages=2,
            limit_per_keyword=10,
            request_delay_sec=2.5,
            enforce_min_delay=False,
        )
        await worker.wait_for_job(jid, timeout=10.0)

        listings_resp = await client.get("/api/v1/listings", params={"page_size": 50})
        items = listings_resp.json()["items"]
        elec_divar = next(i for i in items if i["source_code"] == "divar" and i["external_id"] == "elec0001")
        mock_item = next(i for i in items if i["source_code"] == "mock_market")

        # 5. Non-Divar listing must be cleanly rejected with HTTP 400
        r_non_divar = await client.post(f"/api/v1/listings/{mock_item['id']}/fetch-contact")
        assert r_non_divar.status_code == 400

        # 6. Fetch contact for Divar listing elec0001 (first call hits mock API, second hits DB cache!)
        DivarAuthService._last_contact_fetch_monotonic = 0.0
        r_fetch1 = await client.post(f"/api/v1/listings/{elec_divar['id']}/fetch-contact")
        assert r_fetch1.status_code == 200
        f1 = r_fetch1.json()
        assert f1["ok"] is True
        assert f1["contact_phone"] == "09123334455"
        assert f1["already_cached"] is False
        assert f1["daily_fetches_used"] == 1
        assert f1["daily_quota_remaining"] == 19

        r_fetch2 = await client.post(f"/api/v1/listings/{elec_divar['id']}/fetch-contact")
        assert r_fetch2.status_code == 200
        f2 = r_fetch2.json()
        assert f2["already_cached"] is True
        assert f2["contact_phone"] == "09123334455"
        assert f2["daily_fetches_used"] == 1  # No extra quota consumed!

        # 7. Preview & run universal ContactQueueManager on remaining unfetched Divar listings
        r_prev = await client.post(
            "/api/v1/divar-auth/queue/preview",
            json={"mode": "all_unfetched", "max_items": 5, "delay_sec": 5.0},
        )
        assert r_prev.status_code == 200
        prev = r_prev.json()
        assert prev["authenticated"] is True
        assert prev["matched_total"] >= 2
        assert prev["effective_queue_size"] >= 2

        await queue_mgr.start_queue(
            ContactQueueConfig(mode="all_unfetched", max_items=5, delay_sec=4.0, respect_sleep=False)
        )
        await queue_mgr.wait_for_current(timeout=10.0)
        q_st = (await client.get("/api/v1/divar-auth/queue/status")).json()
        assert q_st["status"] == "completed"
        assert q_st["processed"] == 5
        assert q_st["fetched"] >= 1
        assert q_st["unavailable"] >= 1  # veh00001 was chat_only

        # 8. Opt-in contact export includes contact_phone/contact_status only when include_contacts=True
        exp_no = await client.get("/api/v1/export/preview", params={"tier": "cleaned", "format": "json"})
        assert "contact_phone" not in exp_no.json()["columns"]

        exp_yes = await client.get(
            "/api/v1/export/preview",
            params={"tier": "cleaned", "format": "json", "include_contacts": "true"},
        )
        assert "contact_phone" in exp_yes.json()["columns"]
        assert "contact_status" in exp_yes.json()["columns"]

        dl_yes = await client.post(
            "/api/v1/export",
            json={"tier": "cleaned", "format": "json", "include_contacts": True},
        )
        assert dl_yes.status_code == 200
        exported_rows = dl_yes.json()
        assert any(r.get("contact_phone") == "09123334455" for r in exported_rows)

        # 9. Logout clears token and blocks subsequent unauthenticated fetches
        r_out = await client.post("/api/v1/divar-auth/logout")
        assert r_out.status_code == 200
        assert r_out.json()["session"]["authenticated"] is False

    await queue_mgr.shutdown()
    await worker.shutdown()


@pytest.mark.asyncio
async def test_token_import_crawl_opt_in_contacts_and_429_halt(
    test_db_factory: async_sessionmaker[AsyncSession],
) -> None:
    """Verify browser token import, expired token rejection, crawl-time opt-in phone lookup, and 429 halt."""
    valid_jwt = _make_jwt(3600)
    expired_jwt = _make_jwt(-300)

    contact_map: dict[str, tuple[int, dict[str, Any] | str]] = {
        "elec0001": (
            200,
            {"widget_list": [{"data": {"title": "شماره تماس", "value": "09128889900"}}]},
        ),
        "veh00001": (429, "Too Many Requests"),
    }

    test_settings = Settings(CRAWLER_MIN_DELAY_SEC=2.0, CRAWLER_DEFAULT_DELAY_SEC=2.5)
    auth_service = DivarAuthService(
        settings=test_settings,
        client_factory=lambda: _build_mock_auth_client(
            contact_responses=contact_map, access_jwt=valid_jwt
        ),
    )
    registry = build_test_registry(include_mock_market=False)
    async with test_db_factory() as session:
        await seed_sources(session, registry=registry)

    worker = CrawlerWorkerManager(
        test_db_factory,
        registry=registry,
        settings=test_settings,
        divar_auth_service=auth_service,
    )
    app = create_app()
    app.state.source_registry = registry
    app.state.divar_auth_service = auth_service
    app.state.worker_manager = worker
    app.state.contact_queue_manager = ContactQueueManager(
        test_db_factory, divar_auth_service=auth_service, settings=test_settings
    )

    async def override_get_db():
        async with test_db_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        # Expired token must be rejected
        r_exp = await client.post("/api/v1/divar-auth/token", json={"token_input": expired_jwt})
        assert r_exp.status_code == 422

        # Valid browser Cookie header imports cleanly
        r_imp = await client.post(
            "/api/v1/divar-auth/token",
            json={"token_input": f"did=browser-did-7; token={valid_jwt}"},
        )
        assert r_imp.status_code == 200
        assert r_imp.json()["session"]["authenticated"] is True
        assert r_imp.json()["session"]["has_device_id"] is True

        # Start crawl job with opt-in collect_phone_numbers=True
        # elec0001 fetches phone, veh00001 hits HTTP 429 -> phone lookups halt immediately while listings finish!
        jid = await worker.start_job(
            keywords=["تست"],
            source_ids=["divar"],
            max_pages=1,
            limit_per_keyword=5,
            request_delay_sec=2.5,
            enforce_min_delay=False,
            collect_phone_numbers=True,
            max_contact_fetches=5,
            contact_delay_sec=4.0,
            respect_contact_spacing=False,
        )
        await worker.wait_for_job(jid, timeout=10.0)

        job_detail = (await client.get(f"/api/v1/jobs/{jid}")).json()
        assert job_detail["status"] == "completed"
        assert job_detail["listings_saved"] >= 3  # Listing crawl completed despite contact 429!

        items = (await client.get("/api/v1/listings", params={"page_size": 20})).json()["items"]
        elec = next(i for i in items if i["external_id"] == "elec0001")
        veh = next(i for i in items if i["external_id"] == "veh00001")
        assert elec["contact_phone"] == "09128889900"
        assert veh["contact_status"] == "rate_limited"

        # Session status reflects rate_limited safety halt
        st = (await client.get("/api/v1/divar-auth/status")).json()
        assert st["status"] == "rate_limited"

    await worker.shutdown()
