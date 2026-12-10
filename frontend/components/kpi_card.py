"""KPI metric card component."""

from __future__ import annotations

from typing import Callable

import flet as ft

from frontend.theme.tokens import (
    ACCENT_PRIMARY,
    BG_HOVER,
    BG_SURFACE,
    BORDER_STRONG,
    BORDER_SUBTLE,
    CARD_SHADOW,
    RADIUS_LG,
    RADIUS_MD,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
)


def build_kpi_card(
    title: str,
    value: str,
    subtitle: str = "",
    icon: ft.IconData = ft.Icons.ANALYTICS_OUTLINED,
    accent: str = ACCENT_PRIMARY,
    *,
    compact: bool = False,
    selected: bool = False,
    on_click: Callable | None = None,
    col: dict | int | None = None,
) -> ft.Container:
    """Create a sleek metric KPI card with tinted icon badge and optional interactive click."""
    icon_box_size = 30 if compact else 34
    icon_size = 16 if compact else 18
    value_size = 19 if compact else 22
    pad = 12 if compact else 16

    controls: list[ft.Control] = [
        ft.Row(
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Text(
                    title,
                    size=12,
                    color=TEXT_SECONDARY,
                    weight=ft.FontWeight.W_500,
                    overflow=ft.TextOverflow.ELLIPSIS,
                    max_lines=1,
                    expand=True,
                ),
                ft.Container(
                    width=icon_box_size,
                    height=icon_box_size,
                    border_radius=ft.BorderRadius.all(RADIUS_MD),
                    bgcolor=ft.Colors.with_opacity(0.14, accent),
                    alignment=ft.Alignment.CENTER,
                    content=ft.Icon(icon, size=icon_size, color=accent),
                ),
            ],
        ),
        ft.Text(
            value,
            size=value_size,
            color=TEXT_PRIMARY,
            weight=ft.FontWeight.BOLD,
            overflow=ft.TextOverflow.ELLIPSIS,
            max_lines=1,
        ),
    ]
    if subtitle:
        controls.append(
            ft.Text(
                subtitle,
                size=11,
                color=TEXT_MUTED,
                overflow=ft.TextOverflow.ELLIPSIS,
                max_lines=1,
            )
        )

    base_bg = ft.Colors.with_opacity(0.08, accent) if selected else BG_SURFACE
    base_border = accent if selected else BORDER_SUBTLE

    card = ft.Container(
        content=ft.Column(spacing=6 if compact else 8, controls=controls),
        bgcolor=base_bg,
        border=ft.Border.all(1.5 if selected else 1, base_border),
        border_radius=ft.BorderRadius.all(RADIUS_LG),
        padding=ft.Padding.all(pad),
        shadow=CARD_SHADOW,
        ink=on_click is not None,
        on_click=on_click,
    )
    if col is not None:
        card.col = col
    else:
        card.expand = True

    if on_click is not None and not selected:
        def _on_hover(e: ft.HoverEvent) -> None:
            hovered = str(e.data).lower() == "true"
            card.border = ft.Border.all(1, BORDER_STRONG if hovered else BORDER_SUBTLE)
            card.bgcolor = BG_HOVER if hovered else BG_SURFACE
            if card.page is not None:
                card.update()

        card.on_hover = _on_hover

    return card
