"""SQLAlchemy declarative base and portable PostgreSQL/SQLite column types."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import JSON, BigInteger, Integer
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase

# 64-bit BIGINT on PostgreSQL while remaining AUTOINCREMENT-compatible in SQLite tests.
BIGINT_PK = BigInteger().with_variant(Integer, "sqlite")

# Native JSONB on PostgreSQL 16+ with seamless JSON fallback in SQLite tests.
JSON_TYPE = JSON().with_variant(JSONB(), "postgresql")


def utcnow() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    """Base declarative class for all ORM models."""

    pass
