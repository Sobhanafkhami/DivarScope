"""Authenticated Divar session client for OTP login, token inspection, and contact lookup.

Strict compliance boundaries:
- Never bypasses CAPTCHA, anti-bot challenges, or LoginPlatformDenied gates.
- Never rotates proxies or spoofs device fingerprints.
- Immediately reports auth_required / rate_limited / captcha_required states so callers halt safely.
"""

from __future__ import annotations

import base64
import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Optional

import httpx

from backend.app.utils.persian_text import normalize_digits

AUTH_INITIATE_PAGE_URL = "https://api.divar.ir/v8/auth/open-initiate-page"
AUTH_SEND_CODE_URL = "https://api.divar.ir/v8/auth/send-code"
AUTH_CONSUME_CODE_URL = "https://api.divar.ir/v8/authenticate/signinup/code/consume"
AUTH_REFRESH_SESSION_URL = "https://api.divar.ir/v8/authenticate/session/refresh"
CONTACT_INFO_V2_URL = "https://api.divar.ir/v8/postcontact/web/contact_info_v2/{external_id}"

ALLOWED_OTP_METHODS = {"SMS", "CALL", "BALE"}

_JWT_RE = re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b")
_COOKIE_TOKEN_RE = re.compile(r"(?:^|[;\s'\"])(?:sAccessToken|token)=([^\s;'\"]+)")
_COOKIE_DID_RE = re.compile(r"(?:^|[;\s'\"])did=([^\s;'\"]+)")
_AUTH_HEADER_RE = re.compile(r"(?:Bearer|Basic)\s+([A-Za-z0-9._~+/-]+=*)", re.IGNORECASE)

_IRAN_MOBILE_RE = re.compile(r"(?:\+?98|0098|0)?(9\d{9})")
_IRAN_LANDLINE_RE = re.compile(r"(?<!\d)(0\d{2,3}\d{7,8})(?!\d)")

_CAPTCHA_MARKERS = (
    "captcha",
    "recaptcha",
    "hcaptcha",
    "cf-turnstile",
    "challenge-platform",
    "verify you are human",
)
_SUPPORT_MARKERS = (
    "call_support",
    "پشتیبانی",
    "گزارش",
    "support",
)
_CHAT_ONLY_MARKERS = (
    "چت",
    "chat",
    "شماره تماس مخفی",
    "مخفی شده",
    "امکان تماس تلفنی وجود ندارد",
    "call_disabled",
    "hidden",
)


@dataclass
class DivarOtpResult:
    """Outcome of requesting or resending an OTP code via Divar v8 auth flow."""

    ok: bool
    status: str  # otp_sent | platform_denied | captcha_required | rate_limited | invalid_phone | error
    message: str
    http_status: Optional[int] = None
    pre_auth_session_id: Optional[str] = None
    otp_device_id: Optional[str] = None
    is_legacy: bool = False
    code_length: int = 6


@dataclass
class DivarConfirmResult:
    """Outcome of confirming a Divar v8 OTP code and consuming SuperTokens session."""

    ok: bool
    status: str  # authenticated | invalid_code | expired_code | platform_denied | captcha_required | rate_limited | error
    message: str
    auth_token: Optional[str] = None
    refresh_token: Optional[str] = None
    device_id: Optional[str] = None
    http_status: Optional[int] = None


@dataclass
class DivarContactResult:
    """Outcome of fetching seller contact info for a single Divar listing token."""

    ok: bool
    status: str  # fetched | chat_only | hidden | unavailable | auth_required | rate_limited | captcha_required | not_found | error
    phone_number: Optional[str] = None
    message: str = ""
    http_status: Optional[int] = None
    refreshed_token: Optional[str] = None


def normalize_iran_phone(raw: str) -> str:
    """Normalize Iranian mobile number into canonical 11-digit 09xxxxxxxxx format."""
    if not raw or not raw.strip():
        raise ValueError("Phone number is required.")
    ascii_text = normalize_digits(raw).strip()
    compact = re.sub(r"[\s\-().]+", "", ascii_text)
    if compact.startswith("+98"):
        compact = "0" + compact[3:]
    elif compact.startswith("0098"):
        compact = "0" + compact[4:]
    elif compact.startswith("98") and len(compact) == 12:
        compact = "0" + compact[2:]
    elif compact.startswith("9") and len(compact) == 10:
        compact = "0" + compact

    if not re.fullmatch(r"09\d{9}", compact):
        raise ValueError(
            "Invalid Iranian mobile number. Expected 11-digit format starting with 09 (e.g. 09123456789)."
        )
    return compact


def mask_phone_number(phone: Optional[str]) -> Optional[str]:
    """Return privacy-masked representation like 0912***6789."""
    if not phone:
        return None
    clean = normalize_digits(phone).strip()
    if len(clean) >= 8:
        return f"{clean[:4]}***{clean[-4:]}"
    return "***"


def mask_token_preview(token: Optional[str]) -> Optional[str]:
    """Return short non-sensitive preview of a stored JWT token."""
    if not token:
        return None
    t = token.strip()
    if len(t) <= 16:
        return f"{t[:4]}...{t[-2:]}"
    return f"{t[:10]}...{t[-6:]}"


def extract_divar_token_from_input(raw_input: str) -> tuple[str, Optional[str]]:
    """Extract Divar JWT `token` and optional `did` from raw JWT, Cookie header, Authorization header, or cURL."""
    if not raw_input or not raw_input.strip():
        raise ValueError("Please paste your Divar session token or browser Cookie header.")

    text = raw_input.strip()
    device_id: Optional[str] = None
    did_match = _COOKIE_DID_RE.search(text)
    if did_match:
        device_id = did_match.group(1).strip().strip("\"'")

    token: Optional[str] = None
    cookie_match = _COOKIE_TOKEN_RE.search(text)
    if cookie_match:
        token = cookie_match.group(1).strip().strip("\"'")

    if not token:
        jwt_match = _JWT_RE.search(text)
        if jwt_match:
            token = jwt_match.group(0).strip()

    if not token:
        auth_match = _AUTH_HEADER_RE.search(text)
        if auth_match:
            token = auth_match.group(1).strip().strip("\"'")

    if not token:
        single = text.strip().strip("\"'")
        if " " not in single and "\n" not in single and len(single) >= 24:
            token = single

    if not token or len(token) < 24:
        raise ValueError(
            "Could not find a valid Divar session token. Copy the 'token' cookie value "
            "(usually starts with 'eyJ...') or paste your browser Cookie / cURL snippet."
        )

    return token, device_id


def inspect_jwt_metadata(token: str) -> dict[str, Any]:
    """Safely base64url-decode JWT payload claims (without verifying upstream secret)."""
    parts = token.strip().split(".")
    if len(parts) != 3:
        return {
            "is_jwt": False,
            "expires_at": None,
            "is_expired": False,
            "phone_claim": None,
            "subject": None,
        }

    try:
        payload_b64 = parts[1]
        padding = "=" * (-len(payload_b64) % 4)
        decoded = base64.urlsafe_b64decode(payload_b64 + padding)
        claims = json.loads(decoded.decode("utf-8"))
        if not isinstance(claims, dict):
            claims = {}
    except Exception:
        return {
            "is_jwt": False,
            "expires_at": None,
            "is_expired": False,
            "phone_claim": None,
            "subject": None,
        }

    expires_at: Optional[datetime] = None
    is_expired = False
    exp = claims.get("exp")
    if isinstance(exp, (int, float)) and exp > 0:
        try:
            expires_at = datetime.fromtimestamp(float(exp), tz=timezone.utc)
            is_expired = expires_at <= datetime.now(timezone.utc)
        except Exception:
            expires_at = None

    phone_claim: Optional[str] = None
    for key in ("phone", "phone_number", "mobile", "username"):
        val = claims.get(key)
        if isinstance(val, str) and val.strip():
            try:
                phone_claim = normalize_iran_phone(val)
                break
            except ValueError:
                pass

    sub = claims.get("sub")
    return {
        "is_jwt": True,
        "expires_at": expires_at,
        "is_expired": is_expired,
        "phone_claim": phone_claim,
        "subject": str(sub) if sub is not None else None,
    }


def _normalize_extracted_phone(text: str) -> Optional[str]:
    ascii_text = normalize_digits(text)
    compact = re.sub(r"[\s\-().]+", "", ascii_text)
    m_mobile = _IRAN_MOBILE_RE.search(compact)
    if m_mobile:
        return f"0{m_mobile.group(1)}"
    m_land = _IRAN_LANDLINE_RE.search(compact)
    if m_land:
        return m_land.group(1)
    return None


def _is_support_node(node: dict[str, Any]) -> bool:
    parts = [
        str(node.get("type", "")),
        str(node.get("widget_type", "")),
        str(node.get("title", "")),
        str(node.get("label", "")),
    ]
    action = node.get("action")
    if isinstance(action, dict):
        parts.append(str(action.get("type", "")))
    data = node.get("data")
    if isinstance(data, dict):
        parts.append(str(data.get("title", "")))
        d_act = data.get("action")
        if isinstance(d_act, dict):
            parts.append(str(d_act.get("type", "")))
    joined = " ".join(parts).lower()
    return any(marker in joined for marker in _SUPPORT_MARKERS)


def extract_phone_from_contact_payload(payload: dict[str, Any]) -> tuple[Optional[str], str]:
    """Extract seller phone number from Divar contact_info_v2 JSON response.

    Returns (phone_number, status) where status is one of:
    'fetched', 'chat_only', 'hidden', 'unavailable'.
    """
    if not isinstance(payload, dict):
        return None, "unavailable"

    candidates: list[str] = []

    def _walk(obj: Any) -> None:
        if isinstance(obj, dict):
            if _is_support_node(obj):
                return
            for key in ("phone_number", "phone", "mobile", "telephone"):
                val = obj.get(key)
                if isinstance(val, str) and val.strip():
                    norm = _normalize_extracted_phone(val)
                    if norm:
                        candidates.append(norm)
            act_type = str(obj.get("type", "")).upper()
            if act_type in {"CALL_PHONE", "CALL", "COPY_TO_CLIPBOARD", "OPEN_DIALER"}:
                act_payload = obj.get("payload")
                if isinstance(act_payload, dict):
                    for k in ("phone_number", "value", "text", "number"):
                        v = act_payload.get(k)
                        if isinstance(v, str):
                            norm = _normalize_extracted_phone(v)
                            if norm:
                                candidates.append(norm)
            title = str(obj.get("title", "")).strip()
            value = obj.get("value")
            if isinstance(value, str) and any(
                kw in title for kw in ("شماره", "تماس", "تلفن", "موبایل", "phone", "Phone")
            ):
                norm = _normalize_extracted_phone(value)
                if norm:
                    candidates.append(norm)
            for v in obj.values():
                _walk(v)
        elif isinstance(obj, list):
            for item in obj:
                _walk(item)

    _walk(payload)

    for c in candidates:
        if c.startswith("09") and len(c) == 11:
            return c, "fetched"
    if candidates:
        return candidates[0], "fetched"

    serialized = json.dumps(payload, ensure_ascii=False).lower()
    if any(m in serialized for m in ("مخفی", "hidden")):
        return None, "hidden"
    if any(m in serialized for m in _CHAT_ONLY_MARKERS):
        return None, "chat_only"
    return None, "unavailable"


def _has_captcha_marker(body: str) -> bool:
    low = (body or "").lower()
    return any(marker in low for marker in _CAPTCHA_MARKERS)


def _extract_cookie_from_response(resp: httpx.Response, cookie_name: str) -> Optional[str]:
    """Read a cookie value from httpx Cookies or raw Set-Cookie headers."""
    val = resp.cookies.get(cookie_name)
    if val:
        return str(val).strip()
    pattern = re.compile(rf"(?:^|,\s*){re.escape(cookie_name)}=([^;\r\n]+)")
    for raw_header in resp.headers.get_list("set-cookie"):
        m = pattern.search(raw_header)
        if m and m.group(1).strip():
            return m.group(1).strip()
    return None


def _extract_error_message(data: Any, fallback: str = "") -> str:
    """Extract Persian/English error text from Divar v8 FORM_ERROR or gRPC-style JSON."""
    if not isinstance(data, dict):
        return fallback
    inner_data = data.get("data")
    if isinstance(inner_data, dict):
        field_errs = inner_data.get("field_errors")
        if isinstance(field_errs, dict):
            for v in field_errs.values():
                if isinstance(v, str) and v.strip():
                    return v.strip()
    msg = data.get("message")
    if isinstance(msg, dict):
        for k in ("title", "message", "text"):
            v = msg.get(k)
            if isinstance(v, str) and v.strip():
                return v.strip()
    elif isinstance(msg, str) and msg.strip():
        return msg.strip()
    return fallback


def extract_otp_page_metadata(payload: dict[str, Any]) -> tuple[Optional[str], Optional[str], bool, int]:
    """Parse pre_auth_session_id, device_id, is_legacy, and code_length from Divar v8 page 2 widgets."""
    pre_auth_session_id: Optional[str] = None
    otp_device_id: Optional[str] = None
    is_legacy = False
    code_length = 6

    page = payload.get("page") if isinstance(payload, dict) else None
    widgets = page.get("widget_list") if isinstance(page, dict) else None
    if not isinstance(widgets, list):
        return pre_auth_session_id, otp_device_id, is_legacy, code_length

    for widget in widgets:
        if not isinstance(widget, dict):
            continue
        wtype = str(widget.get("widget_type") or "")
        wdata = widget.get("data")
        if not isinstance(wdata, dict):
            continue

        if wtype == "I_OTP_ROW":
            length = wdata.get("length")
            if isinstance(length, int) and 4 <= length <= 8:
                code_length = length
        elif wtype == "I_HIDDEN_ROW":
            str_field = wdata.get("string_field")
            if isinstance(str_field, dict):
                key = str_field.get("key")
                val = str_field.get("default")
                if key == "pre_auth_session_id" and isinstance(val, str) and val.strip():
                    pre_auth_session_id = val.strip()
                elif key == "device_id" and isinstance(val, str) and val.strip():
                    otp_device_id = val.strip()
            bool_field = wdata.get("bool_field")
            if isinstance(bool_field, dict) and bool_field.get("key") == "is_legacy":
                is_legacy = bool(bool_field.get("default", False))

    if not pre_auth_session_id or not otp_device_id:
        raw_str = json.dumps(payload, ensure_ascii=False)
        if not pre_auth_session_id:
            m_pre = re.search(r'"pre_auth_session_id"\s*:\s*"([^"]+)"', raw_str)
            if m_pre:
                pre_auth_session_id = m_pre.group(1)
        if not otp_device_id:
            m_dev = re.search(r'"device_id"\s*:\s*"([^"]+)"', raw_str)
            if m_dev:
                otp_device_id = m_dev.group(1)

    return pre_auth_session_id, otp_device_id, is_legacy, code_length


class DivarAuthContactClient:
    """Async HTTP client for Divar v8 OTP authentication (SuperTokens) and contact_info_v2 lookup."""

    def __init__(
        self,
        *,
        client: Optional[httpx.AsyncClient] = None,
        timeout_sec: float = 20.0,
    ) -> None:
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(
            follow_redirects=True,
            timeout=timeout_sec,
            headers={
                "Accept": "application/json, text/plain, */*",
                "Accept-Language": "fa-IR,fa;q=0.9,en;q=0.8",
                "Origin": "https://divar.ir",
                "Referer": "https://divar.ir/",
            },
        )

    async def close(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def request_otp(self, phone: str, *, method: str = "SMS") -> DivarOtpResult:
        """Initiate Divar v8 OTP authentication (Page 1 -> Page 2) and return session metadata."""
        normalized = normalize_iran_phone(phone)
        clean_method = (method or "SMS").strip().upper()
        if clean_method not in ALLOWED_OTP_METHODS:
            clean_method = "SMS"

        payload = {
            "specification": {
                "page": 1,
                "is_reload": False,
                "data": {
                    "data": {
                        "phone": {"str": {"value": normalized}},
                        "send_code_method": {"str": {"value": clean_method}},
                    },
                    "online_request_response_data": {},
                },
            }
        }

        try:
            resp = await self._client.post(
                AUTH_INITIATE_PAGE_URL,
                json=payload,
                headers={"Content-Type": "application/json"},
            )
        except httpx.HTTPError as exc:
            return DivarOtpResult(
                ok=False,
                status="error",
                message=f"Network error contacting Divar auth service: {exc}",
            )

        body = resp.text or ""
        try:
            data = resp.json()
        except Exception:
            data = {}

        if _has_captcha_marker(body):
            return DivarOtpResult(
                ok=False,
                status="captcha_required",
                http_status=resp.status_code,
                message=(
                    "Divar requires CAPTCHA verification for login. Please sign in to divar.ir "
                    "in your browser and connect your session token in Method 2."
                ),
            )
        if resp.status_code == 429:
            err_msg = _extract_error_message(
                data, "Divar rate-limited OTP requests (HTTP 429). Wait before trying again."
            )
            return DivarOtpResult(
                ok=False,
                status="rate_limited",
                http_status=429,
                message=err_msg,
            )
        if resp.status_code == 403 or "loginplatformdenied" in body.lower():
            return DivarOtpResult(
                ok=False,
                status="platform_denied",
                http_status=resp.status_code,
                message=(
                    "Divar restricted direct API login (HTTP 403). Please sign in at "
                    "https://divar.ir in your browser and paste your session token in Method 2."
                ),
            )
        if isinstance(data, dict) and data.get("type") == "FORM_ERROR":
            err_msg = _extract_error_message(data, "Invalid phone number or form error.")
            return DivarOtpResult(
                ok=False,
                status="invalid_phone",
                http_status=resp.status_code,
                message=err_msg,
            )
        if resp.status_code == 400:
            err_msg = _extract_error_message(data, "Divar rejected the phone number format.")
            return DivarOtpResult(
                ok=False,
                status="invalid_phone",
                http_status=400,
                message=err_msg,
            )
        if 200 <= resp.status_code < 300:
            pre_auth_id, otp_dev_id, is_legacy, code_len = extract_otp_page_metadata(data)
            if not pre_auth_id or not otp_dev_id:
                return DivarOtpResult(
                    ok=False,
                    status="error",
                    http_status=resp.status_code,
                    message=(
                        "Divar returned 200 OK but did not advance to OTP step "
                        "(missing pre_auth_session_id / device_id)."
                    ),
                )
            return DivarOtpResult(
                ok=True,
                status="otp_sent",
                http_status=resp.status_code,
                pre_auth_session_id=pre_auth_id,
                otp_device_id=otp_dev_id,
                is_legacy=is_legacy,
                code_length=code_len,
                message=(
                    f"{code_len}-digit verification code sent via {clean_method} to "
                    f"{mask_phone_number(normalized)}."
                ),
            )

        err_msg = _extract_error_message(data, f"Divar OTP request failed (HTTP {resp.status_code}).")
        return DivarOtpResult(
            ok=False,
            status="error",
            http_status=resp.status_code,
            message=err_msg,
        )

    async def resend_otp(
        self,
        *,
        pre_auth_session_id: str,
        otp_device_id: str,
        method: str = "SMS",
    ) -> DivarOtpResult:
        """Resend OTP via Divar /v8/auth/send-code using SMS, CALL, or BALE."""
        clean_method = (method or "SMS").strip().upper()
        if clean_method not in ALLOWED_OTP_METHODS:
            clean_method = "SMS"

        payload = {
            "resend_payload": {
                "device_id": otp_device_id,
                "pre_auth_session_id": pre_auth_session_id,
            },
            "method": clean_method,
        }
        try:
            resp = await self._client.post(
                AUTH_SEND_CODE_URL,
                json=payload,
                headers={"Content-Type": "application/json"},
            )
        except httpx.HTTPError as exc:
            return DivarOtpResult(
                ok=False,
                status="error",
                message=f"Network error resending OTP code: {exc}",
            )

        body = resp.text or ""
        try:
            data = resp.json()
        except Exception:
            data = {}

        if _has_captcha_marker(body):
            return DivarOtpResult(
                ok=False,
                status="captcha_required",
                http_status=resp.status_code,
                message="Divar requested CAPTCHA verification during resend.",
            )
        if resp.status_code == 429:
            return DivarOtpResult(
                ok=False,
                status="rate_limited",
                http_status=429,
                message=_extract_error_message(
                    data, "Please wait before requesting another OTP code (HTTP 429)."
                ),
            )
        if 200 <= resp.status_code < 300:
            toast = (
                data.get("toast_message")
                if isinstance(data, dict) and isinstance(data.get("toast_message"), str)
                else None
            )
            return DivarOtpResult(
                ok=True,
                status="otp_sent",
                http_status=resp.status_code,
                pre_auth_session_id=pre_auth_session_id,
                otp_device_id=otp_device_id,
                message=toast or f"Verification code re-sent via {clean_method}.",
            )
        return DivarOtpResult(
            ok=False,
            status="error",
            http_status=resp.status_code,
            message=_extract_error_message(
                data, f"Failed to resend OTP code (HTTP {resp.status_code})."
            ),
        )

    async def confirm_otp(
        self,
        phone: str,
        code: str,
        *,
        pre_auth_session_id: Optional[str] = None,
        otp_device_id: Optional[str] = None,
        is_legacy: bool = False,
        method: str = "SMS",
    ) -> DivarConfirmResult:
        """Verify 6-digit OTP via /v8/auth/open-initiate-page (Page 2) then consume SuperTokens session."""
        normalized = normalize_iran_phone(phone)
        clean_code = normalize_digits(code).strip()
        if not clean_code:
            return DivarConfirmResult(
                ok=False,
                status="invalid_code",
                message="Verification code cannot be empty.",
            )
        if not pre_auth_session_id or not otp_device_id:
            return DivarConfirmResult(
                ok=False,
                status="expired_code",
                message="No active OTP session found. Click 'Send OTP Code' first.",
            )

        clean_method = (method or "SMS").strip().upper()
        if clean_method not in ALLOWED_OTP_METHODS:
            clean_method = "SMS"

        page2_payload = {
            "specification": {
                "page": 2,
                "is_reload": False,
                "data": {
                    "data": {
                        "phone": {"str": {"value": normalized}},
                        "send_code_method": {"str": {"value": clean_method}},
                        "code": {"str": {"value": clean_code}},
                        "device_id": {"str": {"value": otp_device_id}},
                        "pre_auth_session_id": {"str": {"value": pre_auth_session_id}},
                        "is_legacy": {"boolean": {"value": bool(is_legacy)}},
                    },
                    "online_request_response_data": {},
                },
            }
        }

        try:
            resp = await self._client.post(
                AUTH_INITIATE_PAGE_URL,
                json=page2_payload,
                headers={"Content-Type": "application/json"},
            )
        except httpx.HTTPError as exc:
            return DivarConfirmResult(
                ok=False,
                status="error",
                message=f"Network error confirming OTP with Divar: {exc}",
            )

        body = resp.text or ""
        try:
            data = resp.json()
        except Exception:
            data = {}

        if _has_captcha_marker(body):
            return DivarConfirmResult(
                ok=False,
                status="captcha_required",
                http_status=resp.status_code,
                message=(
                    "Divar requires CAPTCHA verification. Sign in via your browser at divar.ir "
                    "and import the session token instead."
                ),
            )
        if resp.status_code == 429:
            return DivarConfirmResult(
                ok=False,
                status="rate_limited",
                http_status=429,
                message=_extract_error_message(
                    data, "Too many confirmation attempts (HTTP 429). Please start again later."
                ),
            )
        if resp.status_code == 403 or "loginplatformdenied" in body.lower():
            return DivarConfirmResult(
                ok=False,
                status="platform_denied",
                http_status=resp.status_code,
                message=(
                    "Divar denied OTP verification (HTTP 403). Please sign in on https://divar.ir "
                    "in your browser and paste your session token in Method 2."
                ),
            )
        if isinstance(data, dict) and data.get("type") == "FORM_ERROR":
            return DivarConfirmResult(
                ok=False,
                status="invalid_code",
                http_status=resp.status_code,
                message=_extract_error_message(data, "کد تایید واردشده اشتباه است."),
            )
        if not (200 <= resp.status_code < 300):
            return DivarConfirmResult(
                ok=False,
                status="invalid_code" if resp.status_code in (400, 401) else "error",
                http_status=resp.status_code,
                message=_extract_error_message(
                    data, f"OTP verification failed (HTTP {resp.status_code})."
                ),
            )

        direct_token = (
            _extract_cookie_from_response(resp, "sAccessToken")
            or _extract_cookie_from_response(resp, "token")
            or (data.get("token") if isinstance(data, dict) else None)
        )
        direct_refresh = _extract_cookie_from_response(resp, "sRefreshToken")
        direct_did = _extract_cookie_from_response(resp, "did")
        if direct_token:
            return DivarConfirmResult(
                ok=True,
                status="authenticated",
                http_status=resp.status_code,
                auth_token=str(direct_token).strip(),
                refresh_token=direct_refresh,
                device_id=direct_did,
                message=f"Authenticated with Divar account {mask_phone_number(normalized)}.",
            )

        st_device_id = otp_device_id
        st_pre_auth_id = pre_auth_session_id
        verified_code = clean_code
        action = data.get("action") if isinstance(data, dict) else None
        if isinstance(action, dict) and action.get("type") == "COMPLETE_OTP_AUTHENTICATION":
            act_payload = action.get("payload") or {}
            if isinstance(act_payload, dict):
                if act_payload.get("code"):
                    verified_code = str(act_payload["code"]).strip()
                st_payload = act_payload.get("super_token_payload")
                if isinstance(st_payload, dict):
                    st_device_id = str(st_payload.get("device_id") or st_device_id)
                    st_pre_auth_id = str(st_payload.get("pre_auth_session_id") or st_pre_auth_id)

        consume_payload = {
            "preAuthSessionId": st_pre_auth_id,
            "deviceId": st_device_id,
            "userInputCode": verified_code,
        }
        try:
            consume_resp = await self._client.post(
                AUTH_CONSUME_CODE_URL,
                json=consume_payload,
                headers={
                    "Content-Type": "application/json",
                    "rid": "passwordless",
                    "st-auth-mode": "cookie",
                },
            )
        except httpx.HTTPError as exc:
            return DivarConfirmResult(
                ok=False,
                status="error",
                message=f"OTP verified, but failed to complete SuperTokens session: {exc}",
            )

        try:
            consume_data = consume_resp.json()
        except Exception:
            consume_data = {}

        st_status = str(consume_data.get("status") or "") if isinstance(consume_data, dict) else ""
        if st_status == "INCORRECT_USER_INPUT_CODE_ERROR":
            return DivarConfirmResult(
                ok=False,
                status="invalid_code",
                http_status=consume_resp.status_code,
                message="کد تایید واردشده اشتباه است.",
            )
        if st_status in ("EXPIRED_USER_INPUT_CODE_ERROR", "RESTART_FLOW_ERROR"):
            return DivarConfirmResult(
                ok=False,
                status="expired_code",
                http_status=consume_resp.status_code,
                message=_extract_error_message(
                    consume_data, "کد تایید منقضی شده است. لطفاً دوباره کد بگیرید."
                ),
            )

        if 200 <= consume_resp.status_code < 300:
            access_token = (
                _extract_cookie_from_response(consume_resp, "sAccessToken")
                or _extract_cookie_from_response(consume_resp, "token")
                or consume_resp.headers.get("st-access-token")
                or (consume_data.get("token") if isinstance(consume_data, dict) else None)
            )
            refresh_token = (
                _extract_cookie_from_response(consume_resp, "sRefreshToken")
                or consume_resp.headers.get("st-refresh-token")
            )
            did_cookie = _extract_cookie_from_response(consume_resp, "did") or direct_did
            if access_token:
                return DivarConfirmResult(
                    ok=True,
                    status="authenticated",
                    http_status=consume_resp.status_code,
                    auth_token=str(access_token).strip(),
                    refresh_token=str(refresh_token).strip() if refresh_token else None,
                    device_id=did_cookie,
                    message=f"Signed in to Divar account {mask_phone_number(normalized)} via OTP.",
                )
            return DivarConfirmResult(
                ok=False,
                status="error",
                http_status=consume_resp.status_code,
                message="Divar confirmed OTP but did not return sAccessToken / token cookie.",
            )

        return DivarConfirmResult(
            ok=False,
            status="invalid_code" if consume_resp.status_code in (400, 401, 410) else "error",
            http_status=consume_resp.status_code,
            message=_extract_error_message(
                consume_data,
                f"Failed to complete Divar SuperTokens login (HTTP {consume_resp.status_code}).",
            ),
        )

    async def refresh_session(self, refresh_token: str) -> DivarConfirmResult:
        """Attempt one polite SuperTokens session refresh using stored sRefreshToken."""
        if not refresh_token or not refresh_token.strip():
            return DivarConfirmResult(
                ok=False, status="expired_code", message="No refresh token stored."
            )
        try:
            resp = await self._client.post(
                AUTH_REFRESH_SESSION_URL,
                json={},
                headers={
                    "Content-Type": "application/json",
                    "rid": "session",
                    "st-auth-mode": "cookie",
                    "Cookie": f"sRefreshToken={refresh_token.strip()}",
                },
            )
        except httpx.HTTPError as exc:
            return DivarConfirmResult(
                ok=False,
                status="error",
                message=f"Network error refreshing Divar session: {exc}",
            )

        if 200 <= resp.status_code < 300:
            new_access = (
                _extract_cookie_from_response(resp, "sAccessToken")
                or _extract_cookie_from_response(resp, "token")
                or resp.headers.get("st-access-token")
            )
            new_refresh = (
                _extract_cookie_from_response(resp, "sRefreshToken")
                or resp.headers.get("st-refresh-token")
                or refresh_token.strip()
            )
            if new_access:
                return DivarConfirmResult(
                    ok=True,
                    status="authenticated",
                    http_status=resp.status_code,
                    auth_token=str(new_access).strip(),
                    refresh_token=str(new_refresh).strip() if new_refresh else None,
                    message="Refreshed Divar access session automatically.",
                )

        return DivarConfirmResult(
            ok=False,
            status="expired_code",
            http_status=resp.status_code,
            message=f"Divar session refresh failed (HTTP {resp.status_code}). Please sign in again.",
        )

    async def fetch_contact_info(
        self,
        external_id: str,
        auth_token: str,
        *,
        device_id: Optional[str] = None,
    ) -> DivarContactResult:
        """Fetch seller contact info via Divar contact_info_v2 using the user's authenticated JWT."""
        token_clean = auth_token.strip()
        cookie_parts = [f"token={token_clean}", f"sAccessToken={token_clean}"]
        if device_id:
            cookie_parts.append(f"did={device_id.strip()}")

        clean_ext = external_id.strip()
        url = CONTACT_INFO_V2_URL.format(external_id=clean_ext)
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token_clean}",
            "Cookie": "; ".join(cookie_parts),
            "Origin": "https://divar.ir",
            "Referer": f"https://divar.ir/v/{clean_ext}",
        }

        try:
            resp = await self._client.post(url, json={}, headers=headers)
        except httpx.HTTPError as exc:
            return DivarContactResult(
                ok=False,
                status="error",
                message=f"Network error contacting Divar contact API: {exc}",
            )

        refreshed = resp.headers.get("X-JWT-REFRESH") or resp.headers.get("x-jwt-refresh")
        refreshed_token = refreshed.strip() if refreshed and len(refreshed.strip()) >= 24 else None
        body = resp.text or ""

        if _has_captcha_marker(body):
            return DivarContactResult(
                ok=False,
                status="captcha_required",
                http_status=resp.status_code,
                refreshed_token=refreshed_token,
                message="Divar presented a CAPTCHA/verification check; stopping contact lookups safely.",
            )

        if resp.status_code == 429:
            return DivarContactResult(
                ok=False,
                status="rate_limited",
                http_status=429,
                refreshed_token=refreshed_token,
                message="Divar rate-limited contact lookups for this account (HTTP 429). Halting immediately.",
            )

        if resp.status_code in (401, 403):
            return DivarContactResult(
                ok=False,
                status="auth_required",
                http_status=resp.status_code,
                message=(
                    f"Divar rejected the session token (HTTP {resp.status_code}). "
                    "Your session may have expired — please reconnect your Divar account."
                ),
            )

        if resp.status_code == 404:
            return DivarContactResult(
                ok=False,
                status="not_found",
                http_status=404,
                refreshed_token=refreshed_token,
                message=f"Listing '{clean_ext}' no longer exists on Divar (HTTP 404).",
            )

        if 200 <= resp.status_code < 300:
            try:
                data = resp.json()
            except Exception:
                return DivarContactResult(
                    ok=False,
                    status="error",
                    http_status=resp.status_code,
                    refreshed_token=refreshed_token,
                    message="Divar returned non-JSON contact payload.",
                )
            phone, status_label = extract_phone_from_contact_payload(data)
            if phone:
                return DivarContactResult(
                    ok=True,
                    status="fetched",
                    phone_number=phone,
                    http_status=resp.status_code,
                    refreshed_token=refreshed_token,
                    message="Seller phone number retrieved successfully.",
                )
            return DivarContactResult(
                ok=True,
                status=status_label,
                phone_number=None,
                http_status=resp.status_code,
                refreshed_token=refreshed_token,
                message=(
                    "Seller only enabled Divar chat (no phone number exposed)."
                    if status_label == "chat_only"
                    else "Seller contact phone is hidden or unavailable for this listing."
                ),
            )

        return DivarContactResult(
            ok=False,
            status="error",
            http_status=resp.status_code,
            refreshed_token=refreshed_token,
            message=f"Unexpected Divar contact API response (HTTP {resp.status_code}).",
        )
