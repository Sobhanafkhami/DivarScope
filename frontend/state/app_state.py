"""Mutable shared state for the independent Flet desktop application."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Callable, Optional


@dataclass
class AppState:
    """Holds navigation state, selected listing/job context, and live connection flags."""

    active_tab_index: int = 0
    sidebar_collapsed: bool = False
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
    divar_quota_limit: int = 25
    divar_quota_remaining: int = 25

    on_navigate: Optional[Callable[[int], None]] = None
    on_status_change: Optional[Callable[[], None]] = None
    on_open_listing: Optional[Callable[[int], None]] = None
    on_open_history: Optional[Callable[[int], None]] = None
