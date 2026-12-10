# DivarScope — Universal Multi-Source Keyword-Based Classified Ads Collector

**DivarScope** is a production-oriented, category-agnostic, multi-source classified advertisements collection platform built with **FastAPI**, **SQLAlchemy 2 Async**, **PostgreSQL 16 (JSONB + GIN)**, **Alembic**, **Pandas/PyArrow**, and an independent **Flet** desktop studio.

Unlike single-category real-estate scrapers, DivarScope is **keyword-first**, **category-agnostic**, and **multi-source from day one**: enter any keyword (e.g., `iPhone 15 Pro Max`, `لپ تاپ ایسوس`, `پراید ۱۳۱`, `استخدام برنامه نویس پایتون`, `میز ناهارخوری`, `دستگاه CNC`, `آپارتمان`, `خدمات طراحی سایت`) without selecting a category manually.

---

## Key Capabilities

- **Multi-Source Architecture (`SourceAdapter` + `SourceRegistry`)**:
  - `DivarSourceAdapter` (`divar`) is implemented as the first source adapter.
  - Designed to plug in additional sources (**Sheypoor**, **Bama**, **Torob**, or international platforms) without modifying the core crawler engine, database schema, API contracts, or Flet UI.
  - **Source Isolation**: Every source runs independently inside a parent `CollectionJob`; rate-limiting or failure in one source never terminates other enabled sources.
- **Universal Keyword Search Engine**:
  - Persian/Arabic character normalization (`ي/ى/ئ -> ی`, `ك -> ک`, numerals, whitespace, case-folding) while preserving original and normalized keywords separately.
  - Configurable matching (`exact`, `partial`, `multi_token`) with non-destructive relevance scoring.
  - Full keyword CRUD, enable/disable, per-keyword stats, and recurring scheduled collection (`KeywordAutoScheduler`).
- **Dynamic JSONB Attributes & Preserved Raw Data**:
  - Common fields (`title`, `description`, `price_amount`, `category`, `subcategory`, `city`, `location`, `published_at`, `status`) live in indexed columns.
  - Category-specific fields (RAM/storage for phones, mileage/gearbox for vehicles, area/rooms for real estate, salary/remote for jobs, axes/power for CNC machines) live natively in PostgreSQL `JSONB` with a GIN index.
  - Original `raw_payload` is stored separately; missing values are never fabricated.
- **Deduplication & Append-Only Historical Snapshots**:
  - Primary deduplication identity is `(source_id, external_id)`.
  - One listing matching multiple keywords creates **one** `listings` row linked to **N** `listing_keywords` rows.
  - Re-observing an ad updates `last_seen_at` and appends a new `listing_snapshots` version **only** when meaningful changes occur (price delta, title/description edit, attribute change, or status change).
- **Compliance-First Scraping Posture**:
  - Respects `robots.txt` (fail-closed) and blocks disallowed paths (`/my-divar/*`, `/new`, `/adminbot`, `/s/*/*?*q=*`).
  - Never bypasses CAPTCHA, login, or WAF; never rotates proxies; never calls private seller phone endpoints; automatically redacts phone numbers/emails found in ad descriptions.
  - Enforces conservative request delays (`>= 2.5s`) and bounded concurrency (`<= 2`).
- **Domain-Independent Export Center**:
  - Export **Raw**, **Cleaned**, or **Complete** (with dynamic attributes and optional historical snapshots) in **CSV**, **JSON**, and **Apache Parquet**.
  - Live preview reports record count, columns, per-column missingness statistics, and estimated file size.
- **Independent 12-Screen Flet Desktop Studio**:
  - Zero backend/crawler imports; communicates strictly through `ApiClient` over REST.
  - Screens: **Dashboard**, **Statistics & Analytics**, **Keyword Manager**, **Create Collection Job**, **Crawler Monitor**, **Source Management**, **Listings Explorer**, **Listing Details**, **Historical Changes**, **Data Quality**, **Export Center**, and **Settings**.

---

## Project Structure

```text
├── backend/app/
│   ├── api/v1/              # FastAPI REST endpoints (sources, keywords, crawler, jobs, listings, stats, quality, export)
│   ├── core/                # Settings, structlog JSON logging, security, exception handlers
│   ├── crawler/
│   │   ├── adapters/        # Abstract SourceAdapter, SourceRegistry, DivarSourceAdapter
│   │   ├── engine/          # MultiSourceCrawlerEngine (source isolation, pause/resume/stop)
│   │   ├── parsers/         # Universal category-agnostic Divar JSON + SSR HTML parser
│   │   ├── pipelines/       # 13-stage modular processing pipeline (sanitizer, price, attributes, dedup, snapshots, quality)
│   │   ├── policies/        # RobotsComplianceChecker, AsyncRateLimiter, restriction detection
│   │   ├── scheduler/       # Multi-job CrawlerWorkerManager & recurring KeywordAutoScheduler
│   │   └── search/          # Keyword normalizer, relevance matcher, KeywordSearchEngine
│   ├── database/            # Async SQLAlchemy engine, portable JSONB/BIGINT types, source seeder
│   ├── models/              # 9 generic ORM models (sources, keywords, collection_jobs, listings, snapshots, etc.)
│   ├── repositories/        # Transaction-safe data access & bulk/single deduplicated upserts
│   ├── schemas/             # Pydantic v2 request/response schemas
│   ├── services/            # Source, Statistics, and CSV/JSON/Parquet Export services
│   └── utils/               # Persian/Arabic text normalization & Jalali calendar parser
├── frontend/                # Independent 12-screen Flet Desktop Studio (zero backend imports)
├── migrations/              # Alembic migrations (PostgreSQL 16 JSONB + GIN index)
├── docker/                  # Backend Dockerfile & container requirements
├── docs/                    # Architecture audit, Multi-Source developer guide, Ubuntu deployment guide
├── scripts/                 # Backend runner, Flet desktop launcher, source seeder
└── tests/                   # Unit, 6-category offline fixture, integration, multi-source acceptance, and E2E tests
```

---

## Quick Start (Local Development)

### 1. Start PostgreSQL + Backend with Docker Compose
```bash
cp .env.example .env
docker compose up -d --build
```
FastAPI interactive docs will be available at `http://127.0.0.1:8000/docs` and health check at `http://127.0.0.1:8000/health`.

### 2. Run Locally with Python Virtual Environment
```bash
python -m venv .venv
.venv\Scripts\activate          # Windows (or: source .venv/bin/activate)
pip install -r requirements.txt

# Apply database migrations and sync sources
alembic upgrade head
python scripts/seed_sources.py

# Start FastAPI backend
python scripts/run_backend.py

# In another terminal, launch the independent Flet Desktop Studio
python scripts/run_frontend.py
```

---

## Running the Automated Test Suite

All tests run completely offline using deterministic multi-category JSON/HTML fixtures, mocked HTTP transports, and an independent second `MockClassifiedsAdapter`:

```bash
pytest -v
```

Test coverage includes:
- Persian/Arabic keyword normalization, matching modes, and Jalali timestamp parsing
- `robots.txt` compliance, restriction detection (`401`/`403`/`429`/CAPTCHA), and PII redaction
- Universal Divar JSON API + SSR HTML parser across **6 distinct categories** (Real Estate, Vehicles, Electronics, Employment, Furniture, Services)
- **Mandatory Multi-Source Architectural Acceptance Test** registering `MockClassifiedsAdapter` alongside `DivarSourceAdapter`, verifying source-aware deduplication, multi-keyword linking, and source isolation
- Full FastAPI REST endpoints, pause/resume/stop lifecycle, historical snapshot diffs, recurring scheduler ticks, CSV/JSON/Parquet exports, Alembic migration roundtrips, and zero-backend-import Flet UI verification.

---

## Documentation

- [Audit, Compliance & System Architecture](docs/AUDIT_AND_ARCHITECTURE.md)
- [Developer Guide: Adding a New Source Adapter](docs/ADDING_A_SOURCE.md)
- [Production Deployment Guide (Ubuntu VPS + Docker)](docs/DEPLOYMENT.md)
