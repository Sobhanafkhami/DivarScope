"""Unit tests for Divar authentication helpers, JWT inspection, OTP widget parsing, and contact payload parsing."""

from __future__ import annotations

import base64
import json
import time

import pytest

from backend.app.crawler.divar_auth_client import (
    extract_divar_token_from_input,
    extract_otp_page_metadata,
    extract_phone_from_contact_payload,
    inspect_jwt_metadata,
    mask_phone_number,
    mask_token_preview,
    normalize_iran_phone,
)


def _make_jwt(claims: dict) -> str:
    hdr = base64.urlsafe_b64encode(json.dumps({"alg": "HS256", "typ": "JWT"}).encode()).decode().rstrip("=")
    body = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
    sig = base64.urlsafe_b64encode(b"signature-bytes-for-test-only").decode().rstrip("=")
    return f"{hdr}.{body}.{sig}"


def test_normalize_and_mask_iran_phone() -> None:
    assert normalize_iran_phone("۰۹۱۲-۳۴۵-۶۷۸۹") == "09123456789"
    assert normalize_iran_phone("+98 912 345 6789") == "09123456789"
    assert normalize_iran_phone("00989123456789") == "09123456789"
    assert normalize_iran_phone("9123456789") == "09123456789"
    assert mask_phone_number("09123456789") == "0912***6789"

    with pytest.raises(ValueError):
        normalize_iran_phone("02188776655")


def test_extract_token_from_raw_cookie_and_curl() -> None:
    jwt = _make_jwt({"sub": "usr_1", "phone": "09123456789", "exp": int(time.time()) + 3600})

    tok1, did1 = extract_divar_token_from_input(jwt)
    assert tok1 == jwt
    assert did1 is None

    cookie_str = f"did=dev-uuid-123; sAccessToken={jwt}; other=1"
    tok2, did2 = extract_divar_token_from_input(cookie_str)
    assert tok2 == jwt
    assert did2 == "dev-uuid-123"
    assert mask_token_preview(tok2) is not None and "..." in mask_token_preview(tok2)

    curl_str = f"curl 'https://api.divar.ir/v8/...' -H 'Cookie: did=abc99; token={jwt}'"
    tok3, did3 = extract_divar_token_from_input(curl_str)
    assert tok3 == jwt
    assert did3 == "abc99"

    meta = inspect_jwt_metadata(jwt)
    assert meta["is_jwt"] is True
    assert meta["is_expired"] is False
    assert meta["phone_claim"] == "09123456789"


def test_extract_otp_page_metadata_from_v8_widgets() -> None:
    payload = {
        "page": {
            "widget_list": [
                {"widget_type": "I_OTP_ROW", "data": {"length": 6}},
                {
                    "widget_type": "I_HIDDEN_ROW",
                    "data": {"string_field": {"key": "pre_auth_session_id", "default": "pre_12345"}},
                },
                {
                    "widget_type": "I_HIDDEN_ROW",
                    "data": {"string_field": {"key": "device_id", "default": "dev_67890"}},
                },
                {
                    "widget_type": "I_HIDDEN_ROW",
                    "data": {"bool_field": {"key": "is_legacy", "default": False}},
                },
            ]
        }
    }
    pre_id, dev_id, is_legacy, code_len = extract_otp_page_metadata(payload)
    assert pre_id == "pre_12345"
    assert dev_id == "dev_67890"
    assert is_legacy is False
    assert code_len == 6


def test_extract_phone_ignores_support_nodes_and_handles_chat_only() -> None:
    # Support node phone must be skipped while seller phone is extracted
    contact_payload = {
        "widget_list": [
            {
                "widget_type": "UNEXPANDABLE_ROW",
                "data": {
                    "title": "تماس با پشتیبانی دیوار",
                    "value": "02143000300",
                    "action": {"type": "CALL_SUPPORT"},
                },
            },
            {
                "widget_type": "UNEXPANDABLE_ROW",
                "data": {
                    "title": "شماره تماس",
                    "value": "۰۹۱۲-۷۶۵-۴۳۲۱",
                    "action": {"type": "CALL_PHONE", "payload": {"phone_number": "۰۹۱۲۷۶۵۴۳۲۱"}},
                },
            },
        ]
    }
    phone, status = extract_phone_from_contact_payload(contact_payload)
    assert status == "fetched"
    assert phone == "09127654321"

    chat_only_payload = {
        "widget_list": [
            {"widget_type": "DESCRIPTION_ROW", "data": {"text": "امکان تماس تلفنی وجود ندارد، فقط چت دیوار"}}
        ]
    }
    phone2, status2 = extract_phone_from_contact_payload(chat_only_payload)
    assert phone2 is None
    assert status2 == "chat_only"

    hidden_payload = {"widget_list": [{"data": {"text": "شماره تماس مخفی شده است"}}]}
    phone3, status3 = extract_phone_from_contact_payload(hidden_payload)
    assert phone3 is None
    assert status3 == "hidden"
