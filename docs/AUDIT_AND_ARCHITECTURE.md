# DivarScope Universal Crawler — Reference Audit, Compliance Findings & System Architecture

## 1. Reference Repository Audit (`Sobhanafkhami/Divar-Crawler`)

Before designing DivarScope Universal Crawler, the reference repository (`Divar-Crawler` / HomeScope AI) was thoroughly audited across backend, crawler, pipelines, database schema, FastAPI routes, Flet desktop frontend, Alembic migrations, Docker setup, and test suite.

### 1.1 Proven Architectural Patterns Reused
- **Strict 4-Layer Decoupling**: Independent Flet desktop client communicating exclusively via async `httpx` REST calls to FastAPI, which orchestrates an asynchronous crawler worker and SQLAlchemy 2.x Async PostgreSQL layer. Zero backend/crawler imports in `frontend/`.
- **Cooperative Non-Blocking Job Execution**: `asyncio.Task`-managed background jobs with cooperative `asyncio.Event` pause/resume and stop signaling so FastAPI's event loop is never blocked.
- **Portable SQLAlchemy 2 Types**: `BIGINT_PK = BigInteger().with_variant(Integer, "sqlite")` and `JSON_TYPE = JSON().with_variant(JSONB(), "postgresql")`, allowing production PostgreSQL 16+ JSONB/GIN indexing alongside fast in-memory SQLite integration tests.
- **Compliance-First Posture**: `RobotsComplianceChecker` (fail-closed), hard minimum request delay enforcement in `Settings`, upstream restriction detection (`401`/`403`/`429`/CAPTCHA/`hasSSRUnauthorizedError`), and automatic PII/phone-number redaction from listing descriptions.
- **Append-Only Historical Snapshots**: Never overwriting historical state; storing explicit change diffs (`changed_fields`, `price_delta`) only when meaningful changes occur.
- **Structured Logging**: `structlog` with JSON output mode for production containers and readable console mode for development.
- **Modern Flet 1.1.4 Design System**: Dark slate-obsidian theme tokens, collapsible sidebar with live API health footer, reusable UI kit cards/dialogs/banners, and `flet_charts` visualizations.

### 1.2 Real-Estate-Specific & Out-of-Scope Dependencies Removed
To build a genuinely universal, category-agnostic, multi-source classifieds platform, the following domain-specific components from the reference project were **intentionally excluded and redesigned**:
- ❌ Hardcoded real-estate listing columns (`area_sqm`, `bedrooms`, `construction_year`, `floor_number`, `total_floors`, `elevator`, `parking`, `storage`, `balcony`, `price_per_sqm`). Replaced with a flexible JSONB `attributes` document indexed via PostgreSQL GIN.
- ❌ Tehran-only `neighborhoods` table and `tehran_neighborhoods.py` lookup dependency. Replaced with universal city/location normalization supporting any city and location.
- ❌ Hardcoded `ALLOWED_CATEGORIES_V1 = {"apartment_sell"}` and real-estate-specific `area.py` / `quality.py` housing price thresholds. Replaced with keyword-first, category-agnostic discovery and domain-independent data quality validation.
- ❌ Housing-price-prediction `ml_ready` export schema and leakage filters. Replaced with universal **Raw**, **Cleaned**, and **Complete** export tiers (CSV, JSON, Parquet).
- ❌ Authenticated Divar OTP / seller phone-number lookup (`divar_auth`, `divar_session`, `contact_queue`). Strictly prohibited by this platform's compliance rules — no private seller contact endpoints are called and no seller phone numbers are collected.

---

## 2. Live Divar Compliance & Public Endpoint Audit (2026-12-10)

Prior to implementing the Divar adapter, live read-only checks were performed against Divar's `robots.txt` files and public search/detail endpoints:

### 2.1 `robots.txt` Inspection
1. **`https://divar.ir/robots.txt`** (`HTTP 200 OK`):
   ```text
   User-agent: *
   Disallow: /my-divar/*
   Disallow: /new
   Disallow: /s/*/*?*q=*
   Disallow: /adminbot
   ```
   - Category-scoped search paths like `/s/tehran/buy-apartment?q=...` are **disallowed** (`Disallow: /s/*/*?*q=*`) and strictly blocked by `RobotsComplianceChecker`.
   - Root/city keyword search paths (`/s/tehran?q=...`, `/s/iran?q=...`) and listing detail pages (`/v/<token>`) are allowed.
2. **`https://api.divar.ir/robots.txt`** (`HTTP 200 OK`):
   ```text
   User-agent: *
   Allow: /
   ```

### 2.2 Verified Public Search & Detail Mechanisms
1. **Public Keyword Search (`POST https://api.divar.ir/v8/postlist/w/search`)**:
   - Permitted under `api.divar.ir/robots.txt`.
   - Category-agnostic (`category: ROOT`) keyword search via `search_data.query` across any configured Iranian city IDs (e.g. Tehran `"1"`, Karaj `"2"`, Mashhad `"3"`, Isfahan `"4"`, Tabriz `"5"`, Shiraz `"6"`, etc.).
   - Returns structured `list_widgets` (`POST_ROW` tokens, titles, price/location hints, thumbnails) and cursor-based `pagination.data` (`has_next_page`, `last_post_date`, `page`, `search_uid`, `viewed_tokens`). Passing `pagination_data` back retrieves subsequent pages cleanly with zero token overlap.
2. **Public Listing Detail (`GET https://api.divar.ir/v8/posts-v2/web/{token}`)**:
   - Permitted under `api.divar.ir/robots.txt`; returns full structured sections (`BREADCRUMB`, `TITLE`, `DESCRIPTION`, `IMAGE`, `LIST_DATA`, `MAP`, `BUSINESS_SECTION`, `TAGS`, `seo`, `share`, `city`, `category`) across ALL classified categories without authentication or private contact calls.
   - `LIST_DATA` exposes dynamic category attributes (`UNEXPANDABLE_ROW`, `GROUP_INFO_ROW`, `GROUP_FEATURE_ROW`, `SELECTOR_ROW` modal items) with both Persian display labels and machine-readable field keys (`action_log.server_side_info.info.field`).
3. **Public SSR HTML Fallback Parser**:
   - `DivarParser` also parses public SSR HTML (`__PRELOADED_STATE__`, `application/ld+json`, BeautifulSoup fallback) so both live JSON API responses and offline HTML/JSON fixtures are handled uniformly.

### 2.3 Hard Compliance Guardrails Enforced in Code
- Respect `robots.txt` (fail-closed before issuing any request).
- Never bypass CAPTCHA, Cloudflare/WAF, or login gates.
- Never rotate proxies to evade restrictions.
- Never call private seller contact endpoints or collect phone numbers; redact incidental phone numbers from descriptions.
- Enforce conservative delays (`CRAWLER_MIN_DELAY_SEC >= 2.5s`, default `3.5s`) and bounded per-source concurrency (`default=1`, `max=2`).
- Halt only the affected source cleanly with `status="stopped_restricted"` on HTTP `401`/`403`/`429`, CAPTCHA indicators, or SSR unauthorized errors, logging the exact reason while isolating other running sources.

---

## 3. High-Level Multi-Source Universal Architecture

```text
+-------------------------------------------------------------------------+
|                   Flet Desktop Studio (Independent)                     |
|  Dashboard | Keywords | Create Job | Monitor | Sources | Explorer       |
|  Listing Detail | History | Analytics | Data Quality | Export | Setting |
|               * Zero backend / DB / crawler imports *                   |
+------------------------------------+------------------------------------+
                                     | Async REST API (httpx)
                                     v
+-------------------------------------------------------------------------+
|                         FastAPI REST Backend                            |
|  /health  /api/v1/sources  /api/v1/keywords  /api/v1/crawler/*          |
|  /api/v1/jobs  /api/v1/listings  /api/v1/statistics  /api/v1/quality    |
|  /api/v1/export/preview   /api/v1/export                                |
+------------------+-----------------------------------+------------------+
                   |                                   |
                   | Async Non-Blocking Execution      | SQLAlchemy 2 Async
                   v                                   v
+-----------------------------------------+  +----------------------------+
|   Multi-Source Universal Crawler Core   |  |     PostgreSQL 16+ DB      |
|  - SourceRegistry (plug-in adapters)    |  |  - sources                 |
|    * DivarSourceAdapter (divar)         |  |  - keywords                |
|    * Future: Sheypoor, Bama, Torob...   |  |  - collection_jobs         |
|  - KeywordSearchEngine (norm & match)   |  |  - collection_job_keywords |
|  - Multi-Job CrawlerWorkerManager       |  |  - listings (JSONB + GIN)  |
|  - Per-Source Isolation & Rate Limiter  |  |  - listing_snapshots       |
|  - 13-Stage Universal Data Pipeline     |  |  - listing_keywords        |
|  - Recurring KeywordAutoScheduler       |  |  - collection_logs         |
+-----------------------------------------+  |  - data_quality_reports    |
                                             +----------------------------+
```

---

## 4. Key Technical Decisions

1. **Source-Aware Identity & Deduplication (`(source_id, external_id)`)**:
   - Every listing belongs to its originating source (`sources.id`).
   - Same ad found across multiple keywords on the same source -> stored **once** in `listings`, linked to N rows in `listing_keywords` with individual `match_type`, `matched_in`, and `relevance_score`.
   - Same real-world item on two different platforms -> stored as separate source-owned listings without false cross-platform merges.
2. **Dynamic JSONB Attributes + Preserved Raw Payload**:
   - Normalized common fields live in typed columns (`title`, `description`, `price_amount`, `category`, `subcategory`, `city`, `location`, `published_at`, `status`).
   - Category-specific attributes live in `listings.attributes` (PostgreSQL `JSONB` with GIN index).
   - Untouched extracted source payloads live in `listings.raw_payload` (separate from normalized data). Missing fields are left `NULL` / omitted and never fabricated.
3. **Meaningful-Change Historical Snapshots**:
   - Deterministic SHA-256 `content_hash` computed over normalized `(title, description, price_amount, status, attributes)`.
   - First collection writes snapshot v1. Re-observation updates `last_seen_at` and `observation_count` without duplicating snapshots; when meaningful fields change, a new append-only `ListingSnapshot` is written with exact `changed_fields` and structured `change_summary` (including `price_delta`).
4. **Source Isolation in Multi-Source Jobs**:
   - A `CollectionJob` spanning multiple keywords and multiple sources creates per-`(keyword, source)` task records (`collection_job_keywords`) and runs each source in its own isolated execution unit with independent rate limiting and error/restriction handling.
   - A restriction or outage in one source marks only that source's tasks failed/restricted while remaining sources complete cleanly (`partial_success`).
5. **Lightweight Persistent Async Scheduler**:
   - Recurring keyword collection schedules persist directly in PostgreSQL (`keywords.schedule_enabled`, `schedule_interval_minutes`, `next_run_at`) and are evaluated by `KeywordAutoScheduler` inside FastAPI's lifespan with zero external broker/Redis/Celery overhead.
6. **Network Security**:
   - PostgreSQL binds exclusively to internal Docker network in production (`docker-compose.prod.yml`) or `127.0.0.1` in local dev, never exposed on `0.0.0.0`.
   - Optional `X-API-Key` header protection secures remote FastAPI connections from the local Flet desktop client.
