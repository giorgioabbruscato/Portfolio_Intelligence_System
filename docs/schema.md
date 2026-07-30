# Database Schema

PostgreSQL with TimescaleDB (time-series prices/metrics) and PGVector (journal embeddings). Extensions are created by `docker/init/01_extensions.sql`.

## Enums

- `AssetType`: `ETF`, `STOCK`, `CASH`
  - `CASH` marks cash-like instruments and the synthetic exposure key used by Analytics (`CASH_TICKER` / sector `Cash`) when folding `portfolios.cash_balance` into weights. Cash on the portfolio is primarily the `cash_balance` column (not a required `assets` row).
- `DecisionStatus`: `proposed` | `accepted` | `rejected` | `outcome_recorded`
  - HITL decision lifecycle (§15): Advisor proposal starts as `proposed`; user accept → `accepted`, reject → `rejected`; recording an outcome after accept → `outcome_recorded`. Defined in `pis.models.enums.DecisionStatus`. Invalid values are rejected by the enum (and by API/schema validation). Advisor persist uses `proposed`. Status transitions do **not** mutate holdings or execute trades.

## Tables

### `portfolios`

Real portfolio entity (replaces opaque free-form `portfolio_id` strings from multi-portfolio MVP).

| Column | Notes |
|--------|--------|
| `id` | Primary key — `String(64)`; shared id space with `holdings.portfolio_id` and `metrics_snapshot.portfolio_id` |
| `name` | Display name |
| `base_currency` | Portfolio reporting currency (e.g. `EUR`, `USD`) |
| `cash_balance` | Cash held in `base_currency` (`Numeric(18,6)`, default `0`; no automatic trade). Included in Analytics exposures as weight `CASH` (sector `Cash`) so asset+cash weights sum to ~1 |
| `benchmark_ticker` | Optional benchmark symbol (`String(32)`, nullable). Normalized uppercase in API; MarketAgent fetches/stores OHLCV for this ticker; Analytics loads its returns for `beta` and excess/TE when set. Not an FK — resolves via `assets.ticker` / `market_prices` at compute time |
| `created_at` | Timestamp (server default `now()`) |

**Seed / default portfolio:**

- Migration seeds a row with `id = 'default'` (and a sensible `name`, e.g. `"Default"`).
- Legacy `holdings` / `metrics_snapshot` rows keep `portfolio_id = 'default'` and thus remain under that seeded portfolio.
- Application and API defaults continue to use `"default"` when no portfolio id is supplied.

**Relation to `holdings` / `metrics_snapshot`:**

- `holdings.portfolio_id` and `metrics_snapshot.portfolio_id` are `String(64)` values that **must equal** an existing `portfolios.id`.
- DB integrity: FK `holdings.portfolio_id` → `portfolios.id` and FK `metrics_snapshot.portfolio_id` → `portfolios.id` (Alembic migration `b7c8d9e0f1a2`). Do not invent portfolio ids that are not rows in `portfolios`.
- Cascades / delete policy: **restrict (4xx)**. `DELETE /portfolios/{id}` returns `409 Conflict` when the portfolio still has `holdings` or `metrics_snapshot` rows; children must be removed first. FKs are restrict/no action (no cascade delete).

**Cash, FX, and benchmark (§14):**

- **Cash:** `cash_balance` is the portfolio cash position in `base_currency`. Analytics `compute_exposures` adds a synthetic `CASH` / `Cash` weight so exposures sum to ~1 with holdings. API `PATCH /portfolios/{id}` can update cash; metrics responses echo current `cash_balance`.
- **FX:** Asset marks in a currency other than `base_currency` are converted via `fx_rates` (latest rate per pair; inverse accepted). Missing required FX → typed `MissingFxRateError` in Analytics (not silent identity).
- **Benchmark:** `benchmark_ticker` configures the comparison series. MarketAgent `fetch_benchmark_for_portfolio` upserts OHLCV; Analytics uses those returns for column `beta` and for `extended_json.excess_return` / `tracking_error` (and `benchmark_present`). Absent/empty benchmark → beta/`excess`/`TE` omitted or typed absence errors where APIs require them (e.g. **422**).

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

### `fx_rates`

FX time series for converting asset prices/holdings into a portfolio `base_currency`. Populated by MarketAgent (`FxFetcher`); consumed by Analytics only (Python math; no LLM).

| Column | Notes |
|--------|--------|
| `time` | Timestamp of the FX observation (PK component) |
| `from_currency` | Source currency code, `String(8)` (PK component; e.g. `USD`) |
| `to_currency` | Target currency code, `String(8)` (PK component; e.g. `EUR`) |
| `rate` | `Numeric(18,8)` — multiply an amount in `from_currency` by `rate` to get `to_currency` |

Composite primary key `(time, from_currency, to_currency)` plus unique constraint `uq_fx_rates_time_pair` on the same triple. Analytics uses the latest rate per pair (inverse pair accepted). Same-currency assets use identity rate `1.0` without a row. Missing required FX → typed `MissingFxRateError` in Analytics.

### `journal_entries` (PGVector)

| Column | Notes |
|--------|--------|
| `id` | Primary key |
| `date` | |
| `decision` | |
| `reasoning_text` | |
| `embedding` | `vector(1536)` via PGVector — length = `EMBEDDING_DIMENSIONS` in `pis.models.journal_entry` |
| `outcome_json` | Updatable after user decision / outcome |
| `status` | Optional `DecisionStatus` (`proposed` \| `accepted` \| `rejected` \| `outcome_recorded`). Advisor advise+persist writes `proposed`; `POST /decisions/confirm` writes `accepted`; `POST /decisions/reject` writes `rejected`; `PATCH /journal/entries/{id}/outcome` sets `outcome_recorded`. Nullable for legacy/manual entries. Does **not** mutate holdings |
| `proposal_json` | Optional JSONB snapshot of `AdvisorProposal` (proposal, rationale, `metric_references`, confidence). Set when Advisor persists a proposal; metric refs are Analytics numbers cited in the proposal |
| `portfolio_id` | Optional `String(64)` scoping the decision to a portfolio (same id space as `portfolios.id`). Set by Advisor advise+persist and optional on confirm/reject/manual create. Used by `GET /decisions` portfolio filter. Nullable for legacy entries |

**Embedding dimension alignment:** the SQLAlchemy column is `Vector(EMBEDDING_DIMENSIONS)` (currently **1536**, matching OpenAI `text-embedding-3-small`). Every `EmbeddingProvider` (`fake`, `openai`, …) must return vectors of exactly that length. A dimension mismatch is a **provider configuration/implementation bug** — the DB/schema does not coerce lengths; inserts or similarity search will fail if the provider drifts.

### `metrics_snapshot` (TimescaleDB)

| Column | Notes |
|--------|--------|
| `time` | Timestamp |
| `portfolio_id` | `String(64)` PK component; aligns with / FK → `portfolios.id` (same id space as holdings) |
| `sharpe` | Computed by Analytics (Python) |
| `drawdown` | Computed by Analytics (Python) |
| `exposures_json` | Weights by asset/sector; includes synthetic `CASH` / `Cash` when `portfolios.cash_balance` > 0 |
| `hhi` | Herfindahl-Hirschman concentration (`Σ w_i²`); nullable for legacy rows |
| `beta` | Portfolio vs `portfolios.benchmark_ticker` returns; `NULL` when benchmark ticker unset or benchmark returns absent |
| `extended_json` | Nested Analytics depth: equity/cumulative series, rolling Sharpe/vol, correlation matrix, return/risk contributions; plus §14 keys `benchmark_present`, `excess_return`, `tracking_error` (null when no usable benchmark overlap). Other keys may be `null` when history too short |

### `news_items`

Headlines fetched by Market (`NewsFetcher`) for Advisor insight context only. Numbers remain Analytics-owned; Market does not call LLM.

| Column | Notes |
|--------|--------|
| `id` | Primary key (serial) |
| `ticker` | Instrument ticker (`String(32)`, indexed) |
| `title` | Headline text |
| `published_at` | Publication timestamp (timezone-aware); when the source omits it, Market stores fetch time |
| `source` | Optional publisher / feed name |
| `url` | Optional article URL |
| `summary` | Optional short summary / snippet |
| `fetched_at` | When Market persisted the row (`server_default=now()`) |

Unique constraint `uq_news_items_ticker_title_published` on `(ticker, title, published_at)` — re-fetch upserts source/url/summary/`fetched_at`. Populated via `MarketAgent.fetch_and_store_news` / `fetch_and_store_news_for_portfolio` (portfolio = distinct holding tickers), `POST /market/news/fetch`, or `scripts/fetch_news.py`.

### `fundamentals_snapshots`

Optional PE / sector snapshot fetched by Market (`FundamentalsFetcher`) for Advisor insight context only. Not used for Analytics math; Market does not call LLM.

| Column | Notes |
|--------|--------|
| `id` | Primary key (serial) |
| `ticker` | Instrument ticker (`String(32)`, unique + indexed) — one latest row per ticker |
| `pe_ratio` | Trailing / reported PE when the provider supplies it (`Float`, nullable) |
| `sector` | Sector label from the provider (`String(64)`, nullable); also refreshes `assets.sector` when the asset row already exists |
| `fetched_at` | When Market persisted/upserted the row (`server_default=now()`) |

Unique constraint `uq_fundamentals_snapshots_ticker` on `(ticker)` — re-fetch upserts `pe_ratio` / `sector` / `fetched_at`. Populated via `MarketAgent.fetch_and_store_fundamentals`.

## Notes

- Schema → Alembic (or equivalent) migrations create all tables from models.
- Embedding dimensionality is fixed by `EMBEDDING_DIMENSIONS` on the `journal_entries.embedding` column; providers must match it (see journal_entries note above).
- Multi-portfolio: `portfolios` is the parent entity; `holdings.portfolio_id` + `metrics_snapshot.portfolio_id` scope Analytics and Advisor and must match `portfolios.id` (seed `"default"`). Implementation order: `TODO.md` section 12 (entity) after section 10 (opaque string scoping).
- Cash / FX / benchmark (§14): `cash_balance` + `AssetType.CASH` exposures; `fx_rates` + `base_currency` conversion; `benchmark_ticker` → Market fetch + Analytics `beta` / excess / TE. No automatic trades.
- Decision lifecycle (§15): `DecisionStatus` is on `journal_entries.status`; Advisor advise+persist stores `proposed` + optional `proposal_json` (metric refs) and `portfolio_id`. `POST /decisions/confirm` stores `accepted`; `POST /decisions/reject` stores `rejected`; subsequent `PATCH /journal/entries/{id}/outcome` stores `outcome_recorded`. `GET /decisions` lists entries newest-first with optional filters (`portfolio_id`, `status`, inclusive `start`/`end` on `date`). Confirm/reject/outcome/list paths do **not** mutate holdings. No automatic trades.
- Market intelligence (§16): `news_items` stores headlines for Advisor context; fetch is ticker- or portfolio-scoped (holding tickers). `AdvisorContextBuilder` loads recent headlines for portfolio holding tickers into `AdvisorContext.recent_news` (prompt insight only). `fundamentals_snapshots` stores PE/sector for Advisor context (upsert by ticker; optional `assets.sector` refresh). No LLM in Market; numeric prompt fields remain Analytics-owned.
- Source of truth for implementation order and acceptance checks: `TODO.md` (section 3 for initial models; section 10 for multi-portfolio strings; section 12 for `portfolios` entity; section 14 for cash/FX/benchmark; section 15 for decision lifecycle; section 16 for news headlines and fundamentals snapshots).
