"""Optional X-API-Key access control dependency and sensitive config scrubbing."""

from __future__ import annotations

import secrets
from typing import Any, Optional

from fastapi import Depends, HTTPException, Security, status
from fastapi.security import APIKeyHeader

from backend.app.core.config import Settings, get_settings

_api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)

SENSITIVE_CONFIG_TOKENS = (
    "secret",
    "password",
    "api_key",
    "apikey",
    "token",
    "cookie",
    "auth",
    "private",
    "credential",
    "proxy_pass",
)


async def verify_api_key(
    provided_key: Optional[str] = Security(_api_key_header),
    settings: Settings = Depends(get_settings),
) -> None:
    """Enforce X-API-Key authentication whenever API_KEY is configured."""
    expected = settings.API_KEY.strip()
    if not expected:
        return
    if not provided_key or not secrets.compare_digest(provided_key, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing X-API-Key header.",
        )


def sanitize_public_config(config: dict[str, Any] | None) -> dict[str, Any]:
    """Strip sensitive configuration keys before exposing source config via API or UI."""
    if not isinstance(config, dict):
        return {}
    safe: dict[str, Any] = {}
    for key, value in config.items():
        lower = str(key).lower()
        if any(tok in lower for tok in SENSITIVE_CONFIG_TOKENS):
            continue
        if isinstance(value, dict):
            safe[key] = sanitize_public_config(value)
        else:
            safe[key] = value
    return safe
