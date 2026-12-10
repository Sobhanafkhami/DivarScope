"""Semantic status badge and quality flag pill components."""

from __future__ import annotations

import flet as ft

from frontend.theme.tokens import (
    ACCENT_CYAN,
    COLOR_ERROR,
    COLOR_INFO,
    COLOR_SUCCESS,
    COLOR_WARNING,
    RADIUS_PILL,
    RADIUS_SM,
    TEXT_MUTED,
    humanize_flag,
)

STATUS_COLORS: dict[str, str] = {
    "running": ACCENT_CYAN,
    "completed": COLOR_SUCCESS,
    "healthy": COLOR_SUCCESS,
    "active": COLOR_SUCCESS,
    "valid": COLOR_SUCCESS,
    "partial_success": COLOR_WARNING,
    "paused": COLOR_WARNING,
    "stopped": COLOR_WARNING,
    "stopping": COLOR_WARNING,
    "degraded": COLOR_WARNING,
    "unavailable": COLOR_WARNING,
    "stopped_restricted": COLOR_ERROR,
    "restricted": COLOR_ERROR,
    "rate_limited": COLOR_ERROR,
    "failed": COLOR_ERROR,
    "error": COLOR_ERROR,
    "rejected": COLOR_ERROR,
    "logged_out": TEXT_MUTED,
    "idle": TEXT_MUTED,
    "unknown": TEXT_MUTED,
    "pending": COLOR_INFO,
}

_STATUS_LABELS: dict[str, str] = {
    "idle": "READY",
    "logged_out": "NOT SIGNED IN",
    "partial_success": "PARTIAL",
    "stopped_restricted": "RATE LIMITED",
}


def build_status_badge(status: str, label_override: str | None = None) -> ft.Container:
    """Create a high-contrast tinted status pill with leading dot indicator."""
    key = (status or "idle").lower()
    color = STATUS_COLORS.get(key, TEXT_MUTED)
    label = label_override or _STATUS_LABELS.get(key, key.replace("_", " ").upper())

    return ft.Container(
        content=ft.Row(
            spacing=6,
            tight=True,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Container(
                    width=6,
                    height=6,
                    bgcolor=color,
                    border_radius=ft.BorderRadius.all(RADIUS_PILL),
                ),
                ft.Text(label, size=11, weight=ft.FontWeight.W_600, color=color),
            ],
        ),
        bgcolor=ft.Colors.with_opacity(0.13, color),
        border=ft.Border.all(1, ft.Colors.with_opacity(0.32, color)),
        border_radius=ft.BorderRadius.all(RADIUS_PILL),
        padding=ft.Padding.symmetric(horizontal=10, vertical=4),
    )


def build_flag_pill(flag: str) -> ft.Container:
    """Create a human-readable semantic pill for a data completeness flag."""
    key = (flag or "").strip().lower()
    if "invalid" in key or "empty" in key or "missing_external" in key or "missing_canonical" in key:
        color = COLOR_ERROR
    elif "missing" in key or "ambiguous" in key:
        color = COLOR_WARNING
    else:
        color = COLOR_INFO

    return ft.Container(
        bgcolor=ft.Colors.with_opacity(0.12, color),
        border=ft.Border.all(1, ft.Colors.with_opacity(0.30, color)),
        border_radius=ft.BorderRadius.all(RADIUS_SM),
        padding=ft.Padding.symmetric(horizontal=8, vertical=3),
        tooltip=flag,
        content=ft.Text(
            humanize_flag(flag),
            size=11,
            color=color,
            weight=ft.FontWeight.W_500,
        ),
    )
