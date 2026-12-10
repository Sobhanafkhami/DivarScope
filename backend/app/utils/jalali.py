"""Pure-Python Jalali (Shamsi) calendar conversion and Persian timestamp parsing."""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Optional

from backend.app.utils.persian_text import normalize_persian_text

IRAN_TZ = timezone(timedelta(hours=3, minutes=30))

JALALI_MONTHS: dict[str, int] = {
    "فروردین": 1,
    "اردیبهشت": 2,
    "خرداد": 3,
    "تیر": 4,
    "مرداد": 5,
    "امرداد": 5,
    "شهریور": 6,
    "مهر": 7,
    "آبان": 8,
    "ابان": 8,
    "آذر": 9,
    "اذر": 9,
    "دی": 10,
    "بهمن": 11,
    "اسفند": 12,
}

_JALALI_DATE_RE = re.compile(
    r"(\d{1,2})\s+([^\d\s,،:]+)\s+(\d{4})(?:[,،\s]+(\d{1,2}):(\d{2}))?"
)
_PUBLISH_LINE_RE = re.compile(r"انتشار\s*آگهی\s*:\s*(.+)")
_UPDATE_LINE_RE = re.compile(r"آخرین\s*به\s*\u200c?روز\s*\u200c?رسانی\s*:\s*(.+)")


def jalali_to_gregorian(jy: int, jm: int, jd: int) -> tuple[int, int, int]:
    """Convert a Jalali (Shamsi) date (jy, jm, jd) to Gregorian (gy, gm, gd)."""
    jy += 1595
    days = (
        -355668
        + (365 * jy)
        + ((jy // 33) * 8)
        + (((jy % 33) + 3) // 4)
        + jd
        + ((jm - 1) * 31 if jm < 7 else ((jm - 7) * 30) + 186)
    )
    gy = 400 * (days // 146097)
    days %= 146097
    if days > 36524:
        days -= 1
        gy += 100 * (days // 36524)
        days %= 36524
        if days >= 365:
            days += 1
    gy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        gy += (days - 1) // 365
        days = (days - 1) % 365
    gd = days + 1
    sal_a = [
        0,
        31,
        29 if ((gy % 4 == 0 and gy % 100 != 0) or (gy % 400 == 0)) else 28,
        31,
        30,
        31,
        30,
        31,
        31,
        30,
        31,
        30,
        31,
    ]
    gm = 0
    while gm < 13 and gd > sal_a[gm]:
        gd -= sal_a[gm]
        gm += 1
    return gy, gm, gd


def parse_jalali_datetime(raw_text: Optional[str]) -> Optional[datetime]:
    """Parse any Persian Jalali datetime snippet like '۳ آبان ۱۴۰۵، ۱۹:۱۹' to UTC."""
    if not raw_text:
        return None
    normalized = normalize_persian_text(raw_text, preserve_newlines=False)
    match = _JALALI_DATE_RE.search(normalized)
    if not match:
        return None

    day = int(match.group(1))
    month_name = match.group(2).strip()
    year = int(match.group(3))
    hour = int(match.group(4)) if match.group(4) is not None else 0
    minute = int(match.group(5)) if match.group(5) is not None else 0

    month = JALALI_MONTHS.get(month_name)
    if month is None:
        return None
    if not (1 <= month <= 12 and 1 <= day <= 31 and 1380 <= year <= 1450):
        return None
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None

    gy, gm, gd = jalali_to_gregorian(year, month, day)
    local_dt = datetime(gy, gm, gd, hour, minute, tzinfo=IRAN_TZ)
    return local_dt.astimezone(timezone.utc)


def parse_divar_timestamps(raw_text: Optional[str]) -> tuple[Optional[datetime], Optional[datetime]]:
    """Extract both (published_at, updated_at) UTC datetimes from Divar's title detail text."""
    if not raw_text:
        return None, None
    normalized = normalize_persian_text(raw_text, preserve_newlines=True)
    published_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    for line in normalized.splitlines():
        pub_m = _PUBLISH_LINE_RE.search(line)
        if pub_m and published_at is None:
            published_at = parse_jalali_datetime(pub_m.group(1))
        upd_m = _UPDATE_LINE_RE.search(line)
        if upd_m and updated_at is None:
            updated_at = parse_jalali_datetime(upd_m.group(1))

    if published_at is None and "انتشار" in normalized:
        published_at = parse_jalali_datetime(normalized)

    return published_at, updated_at
