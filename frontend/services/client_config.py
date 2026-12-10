"""Portable configuration loading & persistence for the independent Flet desktop studio."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

DEFAULT_API_BASE_URL: str = "http://127.0.0.1:8000"


def get_user_config_env_path() -> Path:
    """Return persistent per-user config path (~/.divarscope/.env)."""
    return Path.home() / ".divarscope" / ".env"


def load_frontend_env(source_root: Optional[Path] = None) -> list[Path]:
    """Load environment configuration from project .env and user ~/.divarscope/.env."""
    candidates: list[Path] = []
    root = source_root.resolve() if source_root else Path(__file__).resolve().parents[2]
    candidates.append(root / ".env")
    cwd_env = Path.cwd().resolve() / ".env"
    if cwd_env not in candidates:
        candidates.append(cwd_env)
    user_env = get_user_config_env_path()
    if user_env not in candidates:
        candidates.append(user_env)

    loaded: list[Path] = []
    for path in candidates:
        if path.is_file():
            load_dotenv(path, override=False)
            loaded.append(path)
    return loaded


def _format_env_line(key: str, value: str) -> str:
    cleaned = value.replace("\r", "").replace("\n", "").strip()
    if any(ch in cleaned for ch in (" ", "#", '"', "'")):
        escaped = cleaned.replace("\\", "\\\\").replace('"', '\\"')
        return f'{key}="{escaped}"'
    return f"{key}={cleaned}"


def save_frontend_settings(
    *,
    api_base_url: str,
    api_key: str,
    export_dir: str,
    target_path: Optional[Path] = None,
) -> Path:
    """Persist API URL, API Key, and Export Directory to ~/.divarscope/.env and os.environ."""
    dest = target_path or get_user_config_env_path()
    dest.parent.mkdir(parents=True, exist_ok=True)

    normalized_url = (api_base_url or DEFAULT_API_BASE_URL).strip().rstrip("/")
    normalized_key = (api_key or "").strip()
    normalized_export = (export_dir or "./exports").strip()

    updates = {
        "API_BASE_URL": normalized_url,
        "API_KEY": normalized_key,
        "EXPORT_DIR": normalized_export,
    }

    existing_lines: list[str] = []
    if dest.is_file():
        existing_lines = dest.read_text(encoding="utf-8").splitlines()

    seen: set[str] = set()
    new_lines: list[str] = []
    for line in existing_lines:
        stripped = line.strip()
        matched_key: Optional[str] = None
        if stripped and not stripped.startswith("#") and "=" in stripped:
            k = stripped.split("=", 1)[0].strip()
            if k in updates:
                matched_key = k
        if matched_key is not None:
            if matched_key not in seen:
                new_lines.append(_format_env_line(matched_key, updates[matched_key]))
                seen.add(matched_key)
        else:
            new_lines.append(line)

    for k, v in updates.items():
        if k not in seen:
            new_lines.append(_format_env_line(k, v))

    dest.write_text("\n".join(new_lines) + "\n", encoding="utf-8")

    os.environ["API_BASE_URL"] = normalized_url
    os.environ["API_KEY"] = normalized_key
    os.environ["EXPORT_DIR"] = normalized_export
    return dest
