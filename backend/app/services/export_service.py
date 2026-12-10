"""Domain-independent export service supporting Raw, Cleaned, and Complete tiers in CSV/JSON/Parquet."""

from __future__ import annotations

import io
import json
import re
import unicodedata
from datetime import datetime
from typing import Any, Optional

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.exceptions import DomainError
from backend.app.models.listing import Listing
from backend.app.repositories.listing_repo import ListingRepository

_INVISIBLE_NOISE_RE = re.compile(
    r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u00ad\u200b\u200d\u200e\u200f\u202a-\u202e\u2060\u2066-\u2069\ufeff]"
)
_UNICODE_SPACES_RE = re.compile(r"[\u00a0\u1680\u2000-\u200a\u202f\u205f\u3000]")


def sanitize_export_text(text: str) -> str:
    """Clean invisible bidi/control chars from exported string values while preserving Persian ZWNJ."""
    if not text:
        return text
    cleaned = unicodedata.normalize("NFC", text)
    cleaned = _INVISIBLE_NOISE_RE.sub("", cleaned)
    cleaned = _UNICODE_SPACES_RE.sub(" ", cleaned)
    return cleaned


CLEANED_BASE_COLUMNS: list[str] = [
    "id",
    "source_code",
    "external_id",
    "canonical_url",
    "title",
    "category",
    "subcategory",
    "city",
    "location",
    "price_amount",
    "price_currency",
    "price_type",
    "seller_type",
    "status",
    "published_at",
    "first_seen_at",
    "last_seen_at",
    "last_updated_at",
    "quality_score",
    "is_valid",
    "observation_count",
    "matched_keywords",
]

RAW_EXTRA_COLUMNS: list[str] = [
    "price_raw",
    "description",
    "quality_flags",
    "attributes",
    "images",
    "raw_payload",
]

COMPLETE_EXTRA_COLUMNS: list[str] = [
    "description",
    "price_raw",
    "latitude",
    "longitude",
    "updated_at",
    "attributes",
    "images",
    "quality_flags",
    "content_hash",
]


class ExportService:
    """Builds filtered, domain-independent dataset previews and downloads in CSV, JSON, and Parquet."""

    def __init__(self) -> None:
        self._repo = ListingRepository()

    @staticmethod
    def _validate(fmt: str, tier: str) -> None:
        if fmt not in {"csv", "json", "parquet"}:
            raise DomainError(f"Unsupported format '{fmt}'. Expected csv, json, or parquet.")
        if tier not in {"raw", "cleaned", "complete"}:
            raise DomainError(f"Unsupported export tier '{tier}'. Expected raw, cleaned, or complete.")

    async def _query_rows(
        self,
        session: AsyncSession,
        *,
        tier: str,
        include_history: bool,
        keyword_ids: Optional[list[int]] = None,
        job_id: Optional[str] = None,
        source_codes: Optional[list[str]] = None,
        category: Optional[str] = None,
        city: Optional[str] = None,
        location: Optional[str] = None,
        status: Optional[str] = None,
        min_price: Optional[int] = None,
        max_price: Optional[int] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
    ) -> list[Listing]:
        is_valid_filter = True if tier == "cleaned" else None
        rows, _ = await self._repo.query_listings(
            session,
            keyword_ids=keyword_ids or None,
            job_id=job_id,
            source_codes=source_codes or None,
            category=category,
            city=city,
            location=location,
            status=status,
            min_price=min_price,
            max_price=max_price,
            date_from=date_from,
            date_to=date_to,
            is_valid=is_valid_filter,
            page=1,
            page_size=100_000,
            load_snapshots=(tier == "complete" and include_history),
        )
        return rows

    def _build_records(
        self,
        listings: list[Listing],
        *,
        tier: str,
        include_history: bool,
        flatten_attributes: bool,
        include_contacts: bool = False,
        for_tabular: bool,
    ) -> tuple[list[str], list[dict[str, Any]]]:
        cols = list(CLEANED_BASE_COLUMNS)
        if include_contacts:
            cols.extend(["contact_phone", "contact_status", "contact_fetched_at"])
        if tier == "raw":
            cols.extend(RAW_EXTRA_COLUMNS)
        elif tier == "complete":
            cols.extend(COMPLETE_EXTRA_COLUMNS)
            if include_history:
                cols.append("history")

        dynamic_attr_keys: list[str] = []
        if flatten_attributes and tier in {"cleaned", "complete"}:
            seen_keys: set[str] = set()
            for item in listings:
                for k in (item.attributes or {}).keys():
                    if k not in seen_keys:
                        seen_keys.add(k)
                        dynamic_attr_keys.append(k)
            dynamic_attr_keys.sort()
            for dk in dynamic_attr_keys:
                col_name = f"attr_{dk}"
                if col_name not in cols:
                    cols.append(col_name)

        records: list[dict[str, Any]] = []
        for item in listings:
            kw_names = [
                lnk.keyword.original_keyword
                for lnk in (item.keyword_links or [])
                if lnk.keyword is not None
            ]
            row: dict[str, Any] = {}
            for col in cols:
                if col == "matched_keywords":
                    val: Any = kw_names
                elif col == "history":
                    val = [
                        {
                            "version": snap.snapshot_version,
                            "observed_at": snap.observed_at.isoformat(),
                            "price_amount": snap.price_amount,
                            "status": snap.status,
                            "changed_fields": snap.changed_fields,
                            "change_summary": snap.change_summary,
                        }
                        for snap in (item.snapshots or [])
                    ]
                elif col.startswith("attr_"):
                    attr_k = col[len("attr_") :]
                    val = (item.attributes or {}).get(attr_k)
                else:
                    val = getattr(item, col, None)

                if isinstance(val, datetime):
                    val = val.isoformat()
                elif isinstance(val, str):
                    val = sanitize_export_text(val)
                elif for_tabular and isinstance(val, (list, dict)):
                    val = sanitize_export_text(json.dumps(val, ensure_ascii=False))
                row[col] = val
            records.append(row)

        return cols, records

    @staticmethod
    def _serialize_bytes(
        cols: list[str], records: list[dict[str, Any]], fmt: str
    ) -> tuple[bytes, str]:
        if fmt == "json":
            payload = json.dumps(records, ensure_ascii=False, indent=2).encode("utf-8")
            return payload, "application/json; charset=utf-8"

        df = pd.DataFrame(records, columns=cols)
        if fmt == "csv":
            return df.to_csv(index=False).encode("utf-8-sig"), "text/csv; charset=utf-8"

        # Parquet via PyArrow (safe even when empty or mixed dynamic attribute types)
        if df.empty:
            arrow_fields = []
            for col in cols:
                if col in {"id", "price_amount", "observation_count"}:
                    arrow_fields.append(pa.field(col, pa.int64()))
                elif col in {"latitude", "longitude", "quality_score"}:
                    arrow_fields.append(pa.field(col, pa.float64()))
                elif col == "is_valid":
                    arrow_fields.append(pa.field(col, pa.bool_()))
                else:
                    arrow_fields.append(pa.field(col, pa.string()))
            table = pa.Table.from_pylist([], schema=pa.schema(arrow_fields))
        else:
            # Coerce mixed-type object columns cleanly to string for PyArrow safety
            safe_df = df.copy()
            for col in safe_df.columns:
                if safe_df[col].dtype == "object":
                    types = {type(v) for v in safe_df[col].dropna()}
                    if len(types) > 1:
                        safe_df[col] = safe_df[col].map(
                            lambda v: None if pd.isna(v) else str(v)
                        )
            table = pa.Table.from_pandas(safe_df, preserve_index=False)

        buf = io.BytesIO()
        pq.write_table(table, buf, compression="snappy")
        return buf.getvalue(), "application/octet-stream"

    async def preview_export(
        self,
        session: AsyncSession,
        *,
        format: str = "csv",
        tier: str = "cleaned",
        include_history: bool = False,
        flatten_attributes: bool = False,
        include_contacts: bool = False,
        **filters: Any,
    ) -> dict[str, Any]:
        self._validate(format, tier)
        listings = await self._query_rows(
            session, tier=tier, include_history=include_history, **filters
        )
        cols, all_records = self._build_records(
            listings,
            tier=tier,
            include_history=include_history,
            flatten_attributes=flatten_attributes,
            include_contacts=include_contacts,
            for_tabular=(format != "json"),
        )
        total = len(all_records)
        missing_stats: list[dict[str, Any]] = []
        for col in cols:
            miss = sum(
                1
                for rec in all_records
                if rec.get(col) is None or rec.get(col) == "" or rec.get(col) == "[]" or rec.get(col) == "{}"
            )
            pct = round((miss / total) * 100.0, 2) if total > 0 else 0.0
            missing_stats.append(
                {"column": col, "missing_count": miss, "missing_percent": pct}
            )

        # Estimate file size accurately from sample (or exact for <=200 rows)
        if total == 0:
            est_bytes = 0
        elif total <= 200:
            raw_bytes, _ = self._serialize_bytes(cols, all_records, format)
            est_bytes = len(raw_bytes)
        else:
            sample_n = 50
            sample_bytes, _ = self._serialize_bytes(cols, all_records[:sample_n], format)
            est_bytes = int(round((len(sample_bytes) / sample_n) * total))

        _, sample_json_rows = self._build_records(
            listings[:5],
            tier=tier,
            include_history=include_history,
            flatten_attributes=flatten_attributes,
            include_contacts=include_contacts,
            for_tabular=False,
        )

        return {
            "format": format,
            "tier": tier,
            "row_count": total,
            "columns": cols,
            "missing_value_stats": missing_stats,
            "estimated_file_size_bytes": est_bytes,
            "sample_rows": sample_json_rows,
        }

    async def generate_export(
        self,
        session: AsyncSession,
        *,
        format: str = "csv",
        tier: str = "cleaned",
        include_history: bool = False,
        flatten_attributes: bool = False,
        include_contacts: bool = False,
        **filters: Any,
    ) -> tuple[bytes, str, int]:
        self._validate(format, tier)
        listings = await self._query_rows(
            session, tier=tier, include_history=include_history, **filters
        )
        cols, records = self._build_records(
            listings,
            tier=tier,
            include_history=include_history,
            flatten_attributes=flatten_attributes,
            include_contacts=include_contacts,
            for_tabular=(format != "json"),
        )
        payload, media_type = self._serialize_bytes(cols, records, format)
        return payload, media_type, len(listings)
