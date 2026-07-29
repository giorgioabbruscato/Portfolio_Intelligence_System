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
| `embedding` | Vector column (`vector` extension) |
| `outcome_json` | Updatable after user decision / outcome |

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
- Embedding dimensionality is fixed by the chosen `EmbeddingProvider`; keep provider and column dimension aligned.
- Source of truth for implementation order and acceptance checks: `TODO.md` section 3.
