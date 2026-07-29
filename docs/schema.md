# Database Schema

PostgreSQL with TimescaleDB (time-series prices/metrics) and PGVector (journal embeddings). Extensions are created by `docker/init/01_extensions.sql`.

## Enums

- `AssetType`: `ETF`, `STOCK`

## Tables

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
| `asset_id` | FK → `assets` |
| `quantity` | |
| `avg_cost` | |
| `updated_at` | |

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
| `portfolio_id` | |
| `sharpe` | Computed by Analytics (Python) |
| `drawdown` | Computed by Analytics (Python) |
| `exposures_json` | Weights by asset/sector |

## Notes

- Schema → Alembic (or equivalent) migrations create all tables from models.
- Embedding dimensionality is fixed by `EMBEDDING_DIMENSIONS` on the `journal_entries.embedding` column; providers must match it (see journal_entries note above).
- Source of truth for implementation order and acceptance checks: `TODO.md` section 3.
