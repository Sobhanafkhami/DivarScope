"""Deterministic SHA-256 content hashing for deduplication and change detection."""

from __future__ import annotations

import hashlib
import json
from typing import Any, Optional


def compute_content_hash(
    *,
    title: Optional[str],
    description: Optional[str],
    price_amount: Optional[int],
    price_raw: Optional[str],
    status: str,
    attributes: dict[str, Any],
) -> str:
    """Compute a deterministic SHA-256 hash over meaningful normalized listing fields."""
    canonical = {
        "title": (title or "").strip(),
        "description": (description or "").strip(),
        "price_amount": price_amount,
        "price_raw": (price_raw or "").strip(),
        "status": (status or "active").strip().lower(),
        "attributes": attributes or {},
    }
    encoded = json.dumps(canonical, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode(
        "utf-8"
    )
    return hashlib.sha256(encoded).hexdigest()
