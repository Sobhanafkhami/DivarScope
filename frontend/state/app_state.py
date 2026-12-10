"""Mutable shared state for the independent Flet desktop application."""

from __future__ import annotations

import inspect
import os
from dataclasses import dataclass, field
from typing import Callable, Optional

# Primary 5-hub navigation indices
TAB_HOME = 0
TAB_COLLECT = 1
TAB_LISTINGS = 2
TAB_INSIGHTS = 3
TAB_SETTINGS = 4

# Sub-tab indices within hubs
COLLECT_NEW_SEARCH = 0
COLLECT_LIVE = 1
COLLECT_KEYWORDS = 2

LISTINGS_BROWSE = 0
LISTINGS_CHANGES = 1

INSIGHTS_ANALYTICS = 0
INSIGHTS_QUALITY = 1

SETTINGS_DIVAR = 0
SETTINGS_SOURCES = 1
SETTINGS_APP = 2


@dataclass
class AppState:
    """Holds navigation state, selected listing/job context, and live connection flags."""

    active_tab_index: int = TAB_HOME
    sidebar_collapsed: bool = False
    is_fullscreen: bool = False
    viewport_width: float = 1440.0
    viewport_height: float = 900.0
    backend_online: Optional[bool] = None
    active_worker_state: str = "idle"
    active_jobs_count: int = 0
    selected_listing_id: Optional[int] = None
    selected_job_id: Optional[str] = None
    export_dir: str = field(default_factory=lambda: os.getenv("EXPORT_DIR", "./exports"))

    # Connected Divar account session summary (non-sensitive)
    divar_authenticated: bool = False
    divar_phone_masked: Optional[str] = None
    divar_quota_used: int = 0
    divar_quota_limit: int = 200
    divar_quota_remaining: int = 200

    on_navigate: Optional[Callable[..., None]] = None
    on_status_change: Optional[Callable[[], None]] = None
    on_open_listing: Optional[Callable[[int], None]] = None
    on_open_history: Optional[Callable[[int], None]] = None

    def navigate_to(self, tab_index: int, sub_tab: Optional[int] = None) -> None:
        """Navigate to a primary hub and optionally select an inner tab."""
        if self.on_navigate is None:
            return
        if sub_tab is not None:
            try:
                params = list(inspect.signature(self.on_navigate).parameters.values())
                has_varargs = any(p.kind == inspect.Parameter.VAR_POSITIONAL for p in params)
                if has_varargs or len(params) >= 2:
                    self.on_navigate(tab_index, sub_tab)
                    return
            except (TypeError, ValueError):
                pass
        self.on_navigate(tab_index)
