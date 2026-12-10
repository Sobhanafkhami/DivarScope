"""Deterministic historical change detection and structured snapshot diff calculation."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass
class SnapshotDiff:
    """Structured diff between previous and current listing states."""

    has_meaningful_change: bool
    changed_fields: list[str] = field(default_factory=list)
    change_summary: dict[str, Any] = field(default_factory=dict)


def _normalize_scalar(val: Any) -> Any:
    if isinstance(val, str):
        cleaned = val.strip()
        return cleaned if cleaned else None
    return val


def compute_listing_diff(
    previous: dict[str, Any],
    current: dict[str, Any],
) -> SnapshotDiff:
    """Compare previous vs current listing snapshots across price, title, description, status, and attributes."""
    changed_fields: list[str] = []
    summary: dict[str, Any] = {}

    scalar_fields = ("price_amount", "price_raw", "title", "description", "status")
    for key in scalar_fields:
        old_val = _normalize_scalar(previous.get(key))
        new_val = _normalize_scalar(current.get(key))
        if old_val != new_val:
            changed_fields.append(key)
            entry: dict[str, Any] = {"old": old_val, "new": new_val}
            if key == "price_amount" and isinstance(old_val, int) and isinstance(new_val, int):
                entry["delta"] = new_val - old_val
                if old_val > 0:
                    entry["delta_percent"] = round(((new_val - old_val) / old_val) * 100.0, 2)
            summary[key] = entry

    prev_attrs = previous.get("attributes") if isinstance(previous.get("attributes"), dict) else {}
    curr_attrs = current.get("attributes") if isinstance(current.get("attributes"), dict) else {}
    all_attr_keys = sorted(set(prev_attrs.keys()) | set(curr_attrs.keys()))
    attr_diffs: dict[str, Any] = {}
    for ak in all_attr_keys:
        ov = prev_attrs.get(ak)
        nv = curr_attrs.get(ak)
        if ov != nv:
            changed_fields.append(f"attributes.{ak}")
            attr_diffs[ak] = {"old": ov, "new": nv}
    if attr_diffs:
        summary["attributes"] = attr_diffs

    return SnapshotDiff(
        has_meaningful_change=bool(changed_fields),
        changed_fields=changed_fields,
        change_summary=summary,
    )
