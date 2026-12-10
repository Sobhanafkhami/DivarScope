"""Initial universal multi-source classified ads schema.

Revision ID: 0001_initial_universal_schema
Revises: None
Create Date: 2026-12-10 20:00:00
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial_universal_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

BIGINT_PK = sa.BigInteger().with_variant(sa.Integer(), "sqlite")
JSON_TYPE = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    op.create_table(
        "sources",
        sa.Column("id", BIGINT_PK, primary_key=True, autoincrement=True),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("display_name", sa.String(length=128), nullable=False),
        sa.Column("base_url", sa.String(length=255), nullable=False),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("capabilities", JSON_TYPE, nullable=False),
        sa.Column("config_json", JSON_TYPE, nullable=False),
        sa.Column("health_status", sa.String(length=32), nullable=False, server_default="unknown"),
        sa.Column("last_health_check_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("code", name="uq_sources_code"),
    )
    op.create_index("ix_sources_code", "sources", ["code"], unique=True)
    op.create_index("ix_sources_is_enabled", "sources", ["is_enabled"])
    op.create_index("ix_sources_health_status", "sources", ["health_status"])

    op.create_table(
        "keywords",
        sa.Column("id", BIGINT_PK, primary_key=True, autoincrement=True),
        sa.Column("original_keyword", sa.String(length=255), nullable=False),
        sa.Column("normalized_keyword", sa.String(length=255), nullable=False),
        sa.Column("match_mode", sa.String(length=32), nullable=False, server_default="partial"),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("schedule_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("schedule_interval_minutes", sa.Integer(), nullable=True),
        sa.Column("next_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_success_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_status", sa.String(length=32), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("discovered_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("saved_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("preferred_sources", JSON_TYPE, nullable=False),
        sa.Column("cities", JSON_TYPE, nullable=False),
        sa.Column("max_pages", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("normalized_keyword", name="uq_keywords_normalized_keyword"),
    )
    op.create_index("ix_keywords_normalized_keyword", "keywords", ["normalized_keyword"], unique=True)
    op.create_index("ix_keywords_is_enabled", "keywords", ["is_enabled"])
    op.create_index("ix_keywords_schedule_enabled", "keywords", ["schedule_enabled"])
    op.create_index("ix_keywords_next_run_at", "keywords", ["next_run_at"])

    op.create_table(
        "collection_jobs",
        sa.Column("id", BIGINT_PK, primary_key=True, autoincrement=True),
        sa.Column("job_id", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=True),
        sa.Column("trigger_type", sa.String(length=32), nullable=False, server_default="manual"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column("stop_reason", sa.Text(), nullable=True),
        sa.Column("source_ids", JSON_TYPE, nullable=False),
        sa.Column("config_json", JSON_TYPE, nullable=False),
        sa.Column("pages_processed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("listings_discovered", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("listings_saved", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("listings_updated", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("duplicates_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("progress_percent", sa.Float(), nullable=False, server_default="0"),
        sa.Column("active_source", sa.String(length=64), nullable=True),
        sa.Column("active_keyword", sa.String(length=255), nullable=True),
        sa.Column("last_request_status", sa.String(length=64), nullable=True),
        sa.Column("last_successful_request_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("job_id", name="uq_collection_jobs_job_id"),
    )
    op.create_index("ix_collection_jobs_job_id", "collection_jobs", ["job_id"], unique=True)
    op.create_index("ix_collection_jobs_status", "collection_jobs", ["status"])
    op.create_index("ix_collection_jobs_started_at", "collection_jobs", ["started_at"])
    op.create_index("ix_collection_jobs_status_started", "collection_jobs", ["status", "started_at"])

    op.create_table(
        "collection_job_keywords",
        sa.Column("id", BIGINT_PK, primary_key=True, autoincrement=True),
        sa.Column(
            "job_id",
            sa.String(length=64),
            sa.ForeignKey("collection_jobs.job_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "keyword_id",
            BIGINT_PK,
            sa.ForeignKey("keywords.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "source_code",
            sa.String(length=64),
            sa.ForeignKey("sources.code", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column("stop_reason", sa.Text(), nullable=True),
        sa.Column("pages_processed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("listings_discovered", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("listings_saved", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("listings_updated", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("duplicates_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("job_id", "keyword_id", "source_code", name="uq_job_keyword_source"),
    )
    op.create_index("ix_collection_job_keywords_job_id", "collection_job_keywords", ["job_id"])
    op.create_index("ix_collection_job_keywords_keyword_id", "collection_job_keywords", ["keyword_id"])
    op.create_index("ix_collection_job_keywords_source_code", "collection_job_keywords", ["source_code"])
    op.create_index("ix_job_keywords_job_status", "collection_job_keywords", ["job_id", "status"])

    op.create_table(
        "listings",
        sa.Column("id", BIGINT_PK, primary_key=True, autoincrement=True),
        sa.Column(
            "source_id",
            BIGINT_PK,
            sa.ForeignKey("sources.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("source_code", sa.String(length=64), nullable=False),
        sa.Column("external_id", sa.String(length=128), nullable=False),
        sa.Column("canonical_url", sa.String(length=1024), nullable=False),
        sa.Column("title", sa.String(length=512), nullable=True),
        sa.Column("normalized_title", sa.String(length=512), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("normalized_description", sa.Text(), nullable=True),
        sa.Column("category", sa.String(length=128), nullable=True),
        sa.Column("subcategory", sa.String(length=128), nullable=True),
        sa.Column("city", sa.String(length=128), nullable=True),
        sa.Column("location", sa.String(length=255), nullable=True),
        sa.Column("latitude", sa.Float(), nullable=True),
        sa.Column("longitude", sa.Float(), nullable=True),
        sa.Column("price_amount", sa.BigInteger(), nullable=True),
        sa.Column("price_raw", sa.String(length=256), nullable=True),
        sa.Column("price_currency", sa.String(length=32), nullable=True),
        sa.Column("price_type", sa.String(length=32), nullable=True),
        sa.Column("seller_type", sa.String(length=64), nullable=True),
        sa.Column("attributes", JSON_TYPE, nullable=False),
        sa.Column("images", JSON_TYPE, nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="active"),
        sa.Column("raw_payload", JSON_TYPE, nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("quality_score", sa.Float(), nullable=False, server_default="1"),
        sa.Column("quality_flags", JSON_TYPE, nullable=False),
        sa.Column("is_valid", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("observation_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column(
            "last_job_id",
            sa.String(length=64),
            sa.ForeignKey("collection_jobs.job_id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("source_id", "external_id", name="uq_listings_source_external_id"),
    )
    op.create_index("ix_listings_source_id", "listings", ["source_id"])
    op.create_index("ix_listings_source_code", "listings", ["source_code"])
    op.create_index("ix_listings_external_id", "listings", ["external_id"])
    op.create_index("ix_listings_normalized_title", "listings", ["normalized_title"])
    op.create_index("ix_listings_category", "listings", ["category"])
    op.create_index("ix_listings_subcategory", "listings", ["subcategory"])
    op.create_index("ix_listings_city", "listings", ["city"])
    op.create_index("ix_listings_location", "listings", ["location"])
    op.create_index("ix_listings_price_amount", "listings", ["price_amount"])
    op.create_index("ix_listings_status", "listings", ["status"])
    op.create_index("ix_listings_content_hash", "listings", ["content_hash"])
    op.create_index("ix_listings_source_code_status", "listings", ["source_code", "status"])
    op.create_index("ix_listings_category_subcategory", "listings", ["category", "subcategory"])
    op.create_index("ix_listings_city_location", "listings", ["city", "location"])
    op.create_index("ix_listings_price_status", "listings", ["price_amount", "status"])
    op.create_index("ix_listings_seen_timestamps", "listings", ["first_seen_at", "last_seen_at"])
    op.create_index("ix_listings_valid_quality", "listings", ["is_valid", "quality_score"])
    op.create_index(
        "ix_listings_attributes_gin",
        "listings",
        ["attributes"],
        postgresql_using="gin",
    )

    op.create_table(
        "listing_snapshots",
        sa.Column("id", BIGINT_PK, primary_key=True, autoincrement=True),
        sa.Column(
            "listing_id",
            BIGINT_PK,
            sa.ForeignKey("listings.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "job_id",
            sa.String(length=64),
            sa.ForeignKey("collection_jobs.job_id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("snapshot_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("title", sa.String(length=512), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("price_amount", sa.BigInteger(), nullable=True),
        sa.Column("price_raw", sa.String(length=256), nullable=True),
        sa.Column("price_currency", sa.String(length=32), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="active"),
        sa.Column("attributes", JSON_TYPE, nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("changed_fields", JSON_TYPE, nullable=False),
        sa.Column("change_summary", JSON_TYPE, nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_listing_snapshots_listing_id", "listing_snapshots", ["listing_id"])
    op.create_index("ix_listing_snapshots_observed_at", "listing_snapshots", ["observed_at"])
    op.create_index("ix_snapshots_listing_observed", "listing_snapshots", ["listing_id", "observed_at"])
    op.create_index("ix_snapshots_listing_version", "listing_snapshots", ["listing_id", "snapshot_version"])

    op.create_table(
        "listing_keywords",
        sa.Column("id", BIGINT_PK, primary_key=True, autoincrement=True),
        sa.Column(
            "listing_id",
            BIGINT_PK,
            sa.ForeignKey("listings.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "keyword_id",
            BIGINT_PK,
            sa.ForeignKey("keywords.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "job_id",
            sa.String(length=64),
            sa.ForeignKey("collection_jobs.job_id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("match_type", sa.String(length=32), nullable=False, server_default="search_result"),
        sa.Column("matched_in", JSON_TYPE, nullable=False),
        sa.Column("relevance_score", sa.Float(), nullable=False, server_default="0.5"),
        sa.Column("first_matched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_matched_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("listing_id", "keyword_id", name="uq_listing_keywords_listing_keyword"),
    )
    op.create_index("ix_listing_keywords_listing_id", "listing_keywords", ["listing_id"])
    op.create_index("ix_listing_keywords_keyword_id", "listing_keywords", ["keyword_id"])
    op.create_index(
        "ix_listing_keywords_keyword_relevance",
        "listing_keywords",
        ["keyword_id", "relevance_score"],
    )

    op.create_table(
        "collection_logs",
        sa.Column("id", BIGINT_PK, primary_key=True, autoincrement=True),
        sa.Column(
            "job_id",
            sa.String(length=64),
            sa.ForeignKey("collection_jobs.job_id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("source_code", sa.String(length=64), nullable=True),
        sa.Column("keyword_id", BIGINT_PK, nullable=True),
        sa.Column("level", sa.String(length=16), nullable=False, server_default="INFO"),
        sa.Column("event", sa.String(length=64), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("details", JSON_TYPE, nullable=False),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_collection_logs_job_id", "collection_logs", ["job_id"])
    op.create_index("ix_collection_logs_source_code", "collection_logs", ["source_code"])
    op.create_index("ix_collection_logs_level", "collection_logs", ["level"])
    op.create_index("ix_collection_logs_timestamp", "collection_logs", ["timestamp"])
    op.create_index("ix_collection_logs_job_timestamp", "collection_logs", ["job_id", "timestamp"])
    op.create_index("ix_collection_logs_source_level", "collection_logs", ["source_code", "level"])

    op.create_table(
        "data_quality_reports",
        sa.Column("id", BIGINT_PK, primary_key=True, autoincrement=True),
        sa.Column(
            "job_id",
            sa.String(length=64),
            sa.ForeignKey("collection_jobs.job_id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("source_code", sa.String(length=64), nullable=True),
        sa.Column("total_records", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("valid_records", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("flagged_records", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("missing_title_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("missing_price_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("missing_location_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("missing_category_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("missing_attributes_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("ambiguous_currency_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("duplicate_associations_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("average_quality_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("flag_breakdown", JSON_TYPE, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_data_quality_reports_job_id", "data_quality_reports", ["job_id"])
    op.create_index("ix_data_quality_reports_source_code", "data_quality_reports", ["source_code"])
    op.create_index("ix_data_quality_reports_created_at", "data_quality_reports", ["created_at"])


def downgrade() -> None:
    op.drop_table("data_quality_reports")
    op.drop_table("collection_logs")
    op.drop_table("listing_keywords")
    op.drop_table("listing_snapshots")
    op.drop_table("listings")
    op.drop_table("collection_job_keywords")
    op.drop_table("collection_jobs")
    op.drop_table("keywords")
    op.drop_table("sources")
