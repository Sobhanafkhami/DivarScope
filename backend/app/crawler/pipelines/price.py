"""Domain-independent price normalization supporting Toman, Rial, USD, EUR, negotiable, and free."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

from backend.app.utils.persian_text import normalize_persian_text

_SCALE_PATTERNS: tuple[tuple[str, int], ...] = (
    ("میلیارد", 1_000_000_000),
    ("میلیون", 1_000_000),
    ("ملیون", 1_000_000),
    ("هزار", 1_000),
)

_NEGOTIABLE_MARKERS = ("توافقی", "تماس", "نامشخص", "پیشنهادی", "negotiable", "contact")
_FREE_MARKERS = ("رایگان", "مجانی", "free")
_NUMBER_RE = re.compile(r"(\d+(?:[.,]\d+)?)")


@dataclass
class NormalizedPrice:
    """Separates original raw price text from normalized integer amount and currency."""

    price_raw: Optional[str]
    price_amount: Optional[int]
    price_currency: Optional[str]
    price_type: str  # fixed | negotiable | free | rent | salary | unknown
    flags: list[str] = field(default_factory=list)


def _extract_numeric(norm_text: str) -> Optional[float]:
    compact = re.sub(r"(?<=\d),(?=\d{3}\b)", "", norm_text)
    compact = compact.replace(",", "")
    m = _NUMBER_RE.search(compact)
    if not m:
        return None
    try:
        base = float(m.group(1))
    except ValueError:
        return None

    multiplier = 1
    for word, factor in _SCALE_PATTERNS:
        if word in compact:
            multiplier = factor
            break
    return base * multiplier


def _detect_currency(norm_text: str, currency_hint: Optional[str] = None) -> Optional[str]:
    lower = norm_text.lower()
    if "ریال" in norm_text or "irr" in lower:
        return "RIAL"
    if "تومان" in norm_text or "تومن" in norm_text or "irt" in lower or "toman" in lower:
        return "TOMAN"
    if "دلار" in norm_text or "usd" in lower or "$" in norm_text:
        return "USD"
    if "یورو" in norm_text or "eur" in lower or "€" in norm_text:
        return "EUR"
    if currency_hint:
        h = currency_hint.strip().upper()
        if h in {"TOMAN", "IRT"}:
            return "TOMAN"
        if h in {"RIAL", "IRR"}:
            return "RIAL"
        if h in {"USD", "EUR"}:
            return h
    return None


def normalize_price(
    price_raw: Optional[str],
    *,
    price_numeric_hint: Optional[int] = None,
    price_currency_hint: Optional[str] = None,
    price_type_hint: Optional[str] = None,
) -> NormalizedPrice:
    """Normalize any classified ad price string without guessing ambiguous currencies."""
    resolved_type_default = price_type_hint if price_type_hint in {"rent", "salary"} else "fixed"

    if not price_raw or not str(price_raw).strip():
        if price_numeric_hint is not None and price_numeric_hint > 0 and price_currency_hint:
            curr = _detect_currency("", price_currency_hint) or "TOMAN"
            amt = int(round(price_numeric_hint / 10.0)) if curr == "RIAL" else int(price_numeric_hint)
            return NormalizedPrice(
                price_raw=None,
                price_amount=amt,
                price_currency="TOMAN" if curr == "RIAL" else curr,
                price_type=resolved_type_default,
                flags=[],
            )
        return NormalizedPrice(
            price_raw=price_raw,
            price_amount=None,
            price_currency=None,
            price_type="unknown",
            flags=["missing_price"],
        )

    norm = normalize_persian_text(str(price_raw))
    lower = norm.lower()

    if any(m in lower for m in _FREE_MARKERS):
        return NormalizedPrice(
            price_raw=price_raw,
            price_amount=0,
            price_currency="TOMAN",
            price_type="free",
            flags=[],
        )

    if any(m in lower for m in _NEGOTIABLE_MARKERS):
        return NormalizedPrice(
            price_raw=price_raw,
            price_amount=None,
            price_currency=None,
            price_type="negotiable",
            flags=[],
        )

    currency = _detect_currency(norm, price_currency_hint)
    numeric = _extract_numeric(norm)

    if numeric is None:
        return NormalizedPrice(
            price_raw=price_raw,
            price_amount=None,
            price_currency=currency,
            price_type="unknown",
            flags=["missing_price"],
        )

    if numeric < 0:
        return NormalizedPrice(
            price_raw=price_raw,
            price_amount=None,
            price_currency=currency,
            price_type="unknown",
            flags=["invalid_price"],
        )

    if currency is None:
        return NormalizedPrice(
            price_raw=price_raw,
            price_amount=None,
            price_currency="UNKNOWN",
            price_type="unknown",
            flags=["ambiguous_currency"],
        )

    # Convert RIAL -> TOMAN cleanly for consistent Iranian classifieds analytics; keep USD/EUR intact
    if currency == "RIAL":
        amount = int(round(numeric / 10.0))
        canonical_currency = "TOMAN"
    else:
        amount = int(round(numeric))
        canonical_currency = currency

    return NormalizedPrice(
        price_raw=price_raw,
        price_amount=amount,
        price_currency=canonical_currency,
        price_type=resolved_type_default,
        flags=[],
    )
