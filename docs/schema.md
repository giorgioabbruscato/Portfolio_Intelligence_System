# Database Schema

PostgreSQL with TimescaleDB (time-series prices/metrics) and PGVector (journal embeddings). Extensions are created by `docker/init/01_extensions.sql`.

## Enums

- `AssetType`: `ETF`, `STOCK`

## Tables

### `portfolios`

Real portfolio entity (replaces opaque free-form `portfolio_id` strings from multi-portfolio MVP).

| Column | Notes |
|--------|--------|
| `id` | Primary key — `String(64)`; shared id space with `holdings.portfolio_id` and `metrics_snapshot.portfolio_id` |
| `name` | Display name |
| `base_currency` | Portfolio reporting currency (e.g. `EUR`, `USD`) |
| `cash_balance` | Cash held in `base_currency` (numeric; no automatic trade) |
| `created_at` | Timestamp (server default `now()`) |

**Seed / default portfolio:**

- Migration seeds a row with `id = 'default'` (and a sensible `name`, e.g. `"Default"`).
- Legacy `holdings` / `metrics_snapshot` rows keep `portfolio_id = 'default'` and thus remain under that seeded portfolio.
- Application and API defaults continue to use `"default"` when no portfolio id is supplied.

**Relation to `holdings` / `metrics_snapshot`:**

- `holdings.portfolio_id` and `metrics_snapshot.portfolio_id` are `String(64)` values that **must equal** an existing `portfolios.id`.
- Target integrity: FK `holdings.portfolio_id` → `portfolios.id` and FK `metrics_snapshot.portfolio_id` → `portfolios.id` (or an equivalent documented DB constraint). Until the FK migration lands, string-id alignment is the contract: do not invent portfolio ids that are not rows in `portfolios`.
- Cascades / delete policy for a portfolio that still has holdings are defined by the CRUD API task (4xx or documented cascade) — schema requires referential alignment either way.

### `assets`

| Column | Notes |
|--------|--------|
| `id` | Primary key |
| `ticker` | Unique |
| `type` | `AssetType` |
| `currency` | |
| `sector` | |

### `holdings`

| Column | Notes |
|--------|--------|
| `id` | Primary key |
| `portfolio_id` | `String(64)`; aligns with / FK → `portfolios.id` (default `"default"`) |
| `asset_id` | FK → `assets` (`ON DELETE CASCADE`) |
| `quantity` | |
| `avg_cost` | |
| `updated_at` | |

**Multi-portfolio rules (`portfolio_id`):**

- Default value: `"default"` — required / server default so legacy rows migrate with `portfolio_id = 'default'`.
- Uniqueness: one holding per asset **per portfolio** → unique constraint on `(portfolio_id, asset_id)`.
- Parent: `portfolios` table (see above). `portfolio_id` is no longer an opaque free-form string; it must match a `portfolios.id`.
- FK on `asset_id` → `assets.id`; FK (or documented equivalent) on `portfolio_id` → `portfolios.id`.

### `market_prices` (TimescaleDB hypertable)

| Column | Notes |
|--------|--------|
| `time` | Timestamp (hypertable time dimension) |
| `asset_id` | FK → `assets` |
| OHLCV | Open, high, low, close, volume |

Created as a normal table then converted with `create_hypertable`.

### `journal_entries` (PGVector)

| Column | Notes |
|--------|--------|
| `id` | Primary key |
| `date` | |
| `decision` | |
| `reasoning_text` | |
| `embedding` | `vector(1536)` via PGVector — length = `EMBEDDING_DIMENSIONS` in `pis.models.journal_entry` |
| `outcome_json` | Updatable after user decision / outcome |

**Embedding dimension alignment:** the SQLAlchemy column is `Vector(EMBEDDING_DIMENSIONS)` (currently **1536**, matching OpenAI `text-embedding-3-small`). Every `EmbeddingProvider` (`fake`, `openai`, …) must return vectors of exactly that length. A dimension mismatch is a **provider configuration/implementation bug** — the DB/schema does not coerce lengths; inserts or similarity search will fail if the provider drifts.

### `metrics_snapshot` (TimescaleDB)

| Column | Notes |
|--------|--------|
| `time` | Timestamp |
| `portfolio_id` | `String(64)` PK component; aligns with / FK → `portfolios.id` (same id space as holdings) |
| `sharpe` | Computed by Analytics (Python) |
| `drawdown` | Computed by Analytics (Python) |
| `exposures_json` | Weights by asset/sector |

## Notes

- Schema → Alembic (or equivalent) migrations create all tables from models.
- Embedding dimensionality is fixed by `EMBEDDING_DIMENSIONS` on the `journal_entries.embedding` column; providers must match it (see journal_entries note above).
- Multi-portfolio: `portfolios` is the parent entity; `holdings.portfolio_id` + `metrics_snapshot.portfolio_id` scope Analytics and Advisor and must match `portfolios.id` (seed `"default"`). Implementation order: `TODO.md` section 12 (entity) after section 10 (opaque string scoping).
- Source of truth for implementation order and acceptance checks: `TODO.md` (section 3 for initial models; section 10 for multi-portfolio strings; section 12 for `portfolios` entity).
