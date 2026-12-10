"""Consistent Slate-Obsidian dark design system tokens and formatting helpers for Flet 1.1.4."""

from __future__ import annotations

from typing import Any

import flet as ft

# Core Surfaces
BG_PRIMARY = "#090C12"
BG_SIDEBAR = "#0D1119"
BG_SURFACE = "#121722"
BG_ELEVATED = "#181F2E"
BG_INPUT = "#0E131D"
BG_HOVER = "#1D2638"

# Borders
BORDER_SUBTLE = "#1E2636"
BORDER_DEFAULT = "#2A3447"
BORDER_STRONG = "#3B4760"

# Typography Colors
TEXT_PRIMARY = "#F1F5F9"
TEXT_SECONDARY = "#94A3B8"
TEXT_MUTED = "#64748B"

# Brand & Semantic Palette
ACCENT_PRIMARY = "#6366F1"
ACCENT_PRIMARY_HOVER = "#4F46E5"
ACCENT_PRIMARY_LIGHT = "#818CF8"
ACCENT_CYAN = "#22D3EE"

COLOR_SUCCESS = "#34D399"
COLOR_WARNING = "#FBBF24"
COLOR_ERROR = "#F87171"
COLOR_INFO = "#60A5FA"

CHART_PALETTE = [
    "#6366F1",
    "#22D3EE",
    "#34D399",
    "#FBBF24",
    "#A78BFA",
    "#F472B6",
    "#38BDF8",
]

# Radius & Typography
RADIUS_SM = 6
RADIUS_MD = 8
RADIUS_LG = 12
RADIUS_XL = 16
RADIUS_PILL = 999

FONT_SANS = "Segoe UI"
FONT_MONO = "Consolas"

CARD_SHADOW = ft.BoxShadow(
    spread_radius=0,
    blur_radius=14,
    color=ft.Colors.with_opacity(0.22, "#000000"),
    offset=ft.Offset(0, 4),
)


def build_app_theme() -> ft.Theme:
    """Build the unified dark Material 3 Flet theme."""
    return ft.Theme(
        font_family=FONT_SANS,
        use_material3=True,
        scaffold_bgcolor=BG_PRIMARY,
        card_bgcolor=BG_SURFACE,
        divider_color=BORDER_SUBTLE,
        color_scheme=ft.ColorScheme(
            primary=ACCENT_PRIMARY,
            on_primary=TEXT_PRIMARY,
            primary_container=ft.Colors.with_opacity(0.18, ACCENT_PRIMARY),
            on_primary_container=TEXT_PRIMARY,
            secondary=ACCENT_CYAN,
            on_secondary=BG_PRIMARY,
            surface=BG_SURFACE,
            on_surface=TEXT_PRIMARY,
            on_surface_variant=TEXT_SECONDARY,
            outline=BORDER_DEFAULT,
            outline_variant=BORDER_SUBTLE,
            error=COLOR_ERROR,
            on_error=BG_PRIMARY,
        ),
        scrollbar_theme=ft.ScrollbarTheme(
            thumb_visibility=False,
            thickness=6,
            radius=4,
            thumb_color={
                ft.ControlState.HOVERED: BORDER_STRONG,
                ft.ControlState.DEFAULT: BORDER_DEFAULT,
            },
        ),
        divider_theme=ft.DividerTheme(color=BORDER_SUBTLE, thickness=1, space=1),
        dialog_theme=ft.DialogTheme(
            bgcolor=BG_SURFACE,
            elevation=8,
            shape=ft.RoundedRectangleBorder(radius=RADIUS_XL),
            title_text_style=ft.TextStyle(
                size=16, weight=ft.FontWeight.W_600, color=TEXT_PRIMARY, font_family=FONT_SANS
            ),
            content_text_style=ft.TextStyle(
                size=13, color=TEXT_SECONDARY, font_family=FONT_SANS
            ),
            barrier_color=ft.Colors.with_opacity(0.65, "#000000"),
        ),
        checkbox_theme=ft.CheckboxTheme(
            fill_color={
                ft.ControlState.SELECTED: ACCENT_PRIMARY,
                ft.ControlState.DEFAULT: "transparent",
            },
            check_color=TEXT_PRIMARY,
            border_side=ft.BorderSide(1.5, BORDER_STRONG),
            shape=ft.RoundedRectangleBorder(radius=4),
        ),
    )


def card_container(
    content: ft.Control,
    padding: int = 18,
    expand: bool | int | None = None,
    bgcolor: str = BG_SURFACE,
    border_color: str = BORDER_SUBTLE,
    shadow: bool = True,
    col: dict | int | None = None,
) -> ft.Container:
    """Build a standardized elevated surface card."""
    kwargs: dict[str, Any] = {
        "content": content,
        "bgcolor": bgcolor,
        "border": ft.Border.all(1, border_color),
        "border_radius": ft.BorderRadius.all(RADIUS_LG),
        "padding": ft.Padding.all(padding),
        "expand": expand if expand else None,
        "shadow": CARD_SHADOW if shadow else None,
    }
    if col is not None:
        kwargs["col"] = col
    return ft.Container(**kwargs)


def format_price(
    amount: int | float | None,
    currency: str | None = "TOMAN",
    raw_fallback: str | None = None,
    price_type: str | None = None,
) -> str:
    """Format universal ad price cleanly across currencies and negotiable/free states."""
    if price_type == "free":
        return "Free"
    if price_type == "negotiable" and amount is None:
        return "Negotiable"
    if amount is None:
        return raw_fallback or "—"
    val = int(round(amount))
    curr = (currency or "TOMAN").upper()
    suffix = "Toman" if curr == "TOMAN" else curr
    if abs(val) >= 1_000_000_000:
        return f"{val / 1_000_000_000:,.2f}B {suffix}"
    if abs(val) >= 1_000_000:
        return f"{val / 1_000_000:,.1f}M {suffix}"
    return f"{val:,} {suffix}"


def format_int(val: int | None) -> str:
    return f"{val:,}" if val is not None else "—"


def format_timestamp(ts: str | None, fallback: str = "—") -> str:
    if not ts:
        return fallback
    cleaned = str(ts).strip().replace("T", " ").replace("Z", "")
    return cleaned[:16] if len(cleaned) >= 16 else cleaned


def format_bytes(num_bytes: int) -> str:
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes / (1024 * 1024):.2f} MB"


_WORKER_LABELS: dict[str, str] = {
    "idle": "Ready",
    "running": "Collecting",
    "paused": "Paused",
    "stopping": "Stopping",
}

_FLAG_LABELS: dict[str, str] = {
    "missing_price": "Missing Price",
    "ambiguous_currency": "Unclear Currency",
    "missing_location": "Missing Location",
    "missing_category": "Missing Category",
    "missing_attributes": "No Extra Specs",
    "missing_title": "Missing Title",
    "invalid_price": "Invalid Price",
    "missing_external_id": "Missing Ad ID",
    "missing_canonical_url": "Missing Ad Link",
}


def humanize_worker_state(state: str | None) -> str:
    key = (state or "idle").strip().lower()
    return _WORKER_LABELS.get(key, key.replace("_", " ").title())


def humanize_flag(flag: str | None) -> str:
    key = (flag or "").strip().lower()
    return _FLAG_LABELS.get(key, key.replace("_", " ").title() or "Unknown")


def show_toast(
    page: ft.Page | None,
    message: str,
    is_error: bool = False,
    variant: str | None = None,
) -> None:
    """Display a clean floating snackbar notification safely."""
    if page is None:
        return

    resolved = variant or ("error" if is_error else "success")
    icon_map = {
        "success": (ft.Icons.CHECK_CIRCLE_ROUNDED, COLOR_SUCCESS),
        "error": (ft.Icons.ERROR_OUTLINE_ROUNDED, COLOR_ERROR),
        "warning": (ft.Icons.WARNING_AMBER_ROUNDED, COLOR_WARNING),
        "info": (ft.Icons.INFO_OUTLINE_ROUNDED, COLOR_INFO),
    }
    icon_name, accent = icon_map.get(resolved, (ft.Icons.INFO_OUTLINE_ROUNDED, COLOR_INFO))

    snack = ft.SnackBar(
        content=ft.Row(
            spacing=10,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Icon(icon_name, size=18, color=accent),
                ft.Text(message, color=TEXT_PRIMARY, size=13, weight=ft.FontWeight.W_500, expand=True),
            ],
        ),
        bgcolor=BG_ELEVATED,
        behavior=ft.SnackBarBehavior.FLOATING,
        shape=ft.RoundedRectangleBorder(radius=10),
        show_close_icon=True,
        close_icon_color=TEXT_SECONDARY,
        duration=3800,
        elevation=6,
    )
    page.show_dialog(snack)
