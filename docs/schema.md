# Database Schema

PostgreSQL with TimescaleDB (time-series prices/metrics) and PGVector (journal embeddings). Extensions are created by `docker/init/01_extensions.sql`.

## Enums

- `AssetType`: `ETF`, `STOCK`, `CASH`
  - `CASH` marks cash-like instruments and the synthetic exposure key used by Analytics (`CASH_TICKER` / sector `Cash`) when folding `portfolios.cash_balance` into weights. Cash on the portfolio is primarily the `cash_balance` column (not a required `assets` row).
- `DecisionStatus`: `proposed` | `accepted` | `rejected` | `outcome_recorded`
  - HITL decision lifecycle (§15): Advisor proposal starts as `proposed`; user accept → `accepted`, reject → `rejected`; recording an outcome after accept → `outcome_recorded`. Defined in `pis.models.enums.DecisionStatus`. Invalid values are rejected by the enum (and by API/schema validation). Advisor persist uses `proposed`. Status transitions do **not** mutate holdings or execute trades.
- `AlertMetric`: `drawdown` | `sector_weight_max` | `cash_min` | `sharpe`
  - Metrics an `AlertRule` may watch (§25). Evaluated in Python against Analytics / portfolio state. Defined in `pis.models.enums.AlertMetric`. Alerts **notify only** — never place orders or mutate holdings.
- `AlertOperator`: `lt` | `lte` | `gt` | `gte` | `eq`
  - Comparison of observed metric value vs `AlertRule.threshold`. Defined in `pis.models.enums.AlertOperator`.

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
| `time` | Timestamp (hypertable time dimension); composite PK with `asset_id` |
| `asset_id` | FK → `assets.id` (`ON DELETE CASCADE`); composite PK with `time` |
| `open` | `Numeric(18,6)` |
| `high` | `Numeric(18,6)` |
| `low` | `Numeric(18,6)` |
| `close` | `Numeric(18,6)` |
| `volume` | `Numeric(24,6)` |

Composite primary key `(time, asset_id)`; unique constraint `uq_market_prices_time_asset` on the same pair. Created as a normal table then converted with `create_hypertable('market_prices', 'time')` (Alembic `228b8ac863df`). This is the only hypertable in the current migration chain.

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
| `portfolio_id` | Optional `String(64)` scoping the decision to a portfolio (same id space as `portfolios.id`). Set by Advisor advise+persist and optional on confirm/reject/manual create. Used by `GET /decisions` portfolio filter. Nullable for legacy entries; **no DB FK** to `portfolios` (unlike holdings/metrics) — migration `g2h3i4j5k6l7` |
| `created_at` | Timestamp (`server_default=now()`) |

**Embedding dimension alignment:** the SQLAlchemy column is `Vector(EMBEDDING_DIMENSIONS)` (currently **1536**, matching OpenAI `text-embedding-3-small`). Every `EmbeddingProvider` (`fake`, `openai`, …) must return vectors of exactly that length. A dimension mismatch is a **provider configuration/implementation bug** — the DB/schema does not coerce lengths; inserts or similarity search will fail if the provider drifts.

### `metrics_snapshot` (time-series table)

Point-in-time Analytics output. Lives in the Timescale-enabled Postgres; **not** converted to a hypertable (only `market_prices` is). Composite primary key `(time, portfolio_id)`. Extended columns added in Alembic `c8d9e0f1a2b3`.

| Column | Notes |
|--------|--------|
| `time` | Timestamp (PK component) |
| `portfolio_id` | `String(64)` PK component; FK → `portfolios.id` (`fk_metrics_snapshot_portfolio_id`, migration `b7c8d9e0f1a2`) |
| `sharpe` | Computed by Analytics (Python); nullable |
| `drawdown` | Computed by Analytics (Python); nullable |
| `exposures_json` | JSONB weights by asset/sector; includes synthetic `CASH` / `Cash` when `portfolios.cash_balance` > 0 |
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

### `alert_rules`

User-defined threshold rules for portfolio metrics (§25). Breach evaluation and notifiers come later; this table stores the rule definition. **Notify, don't trade** — no auto-rebalance / order columns.

| Column | Notes |
|--------|--------|
| `id` | Primary key (serial) |
| `portfolio_id` | `String(64)`; FK → `portfolios.id` (`fk_alert_rules_portfolio_id`); default `"default"` |
| `metric` | `AlertMetric` (`drawdown` / `sector_weight_max` / `cash_min` / `sharpe`); stored as string (`native_enum=False`) |
| `operator` | `AlertOperator` (`lt` / `lte` / `gt` / `gte` / `eq`); stored as string |
| `threshold` | Numeric soglia compared to the observed metric (`Float`) |
| `active` | When `false`, evaluators skip the rule (`Boolean`, default `true`) |
| `created_at` | Timestamp (`server_default=now()`) |

Indexed on `portfolio_id`. Cascade: deleting a rule deletes its `alert_events` (ORM `cascade="all, delete-orphan"` + FK `ON DELETE CASCADE` on events).

### `alert_events`

Persisted breach / notification records for an `AlertRule`. Insert when a rule fires; optional external notifier is separate. **Does not** mutate holdings or execute trades.

| Column | Notes |
|--------|--------|
| `id` | Primary key (serial) |
| `rule_id` | FK → `alert_rules.id` (`fk_alert_events_rule_id`, `ON DELETE CASCADE`) |
| `portfolio_id` | `String(64)`; FK → `portfolios.id` (`fk_alert_events_portfolio_id`); denormalized for portfolio-scoped queries; default `"default"` |
| `triggered_at` | When the breach was recorded (`server_default=now()`) |
| `metric_value` | Observed metric at trigger time (`Float`) |
| `message` | Optional human-readable notice (`Text`, nullable) |
| `details_json` | Optional JSONB context (e.g. sector name, snapshot time); nullable |

Indexed on `rule_id` and `portfolio_id`. Migration: Alembic `j5k6l7m8n9o0`.

## Notes

- ORM source of truth: `src/pis/models/`. Schema changes ship via Alembic under `alembic/versions/`.
- Current migration head: `j5k6l7m8n9o0` (`alert_rules` / `alert_events`), revising `i4j5k6l7m8n9` ← `h3i4j5k6l7m8` ← `g2h3i4j5k6l7` ← `f1a2b3c4d5e6` ← `e0f1a2b3c4d5` ← `d9e0f1a2b3c4` ← `c8d9e0f1a2b3` ← `b7c8d9e0f1a2` ← `a1b2c3d4e5f6` ← `228b8ac863df`.
- Schema → Alembic migrations create/alter all tables to match models (string enums use `native_enum=False`, so new `AssetType` / `DecisionStatus` / `AlertMetric` / `AlertOperator` values do not require a Postgres enum ALTER).
- Embedding dimensionality is fixed by `EMBEDDING_DIMENSIONS` on the `journal_entries.embedding` column; providers must match it (see journal_entries note above).
- Multi-portfolio: `portfolios` is the parent entity; `holdings.portfolio_id` + `metrics_snapshot.portfolio_id` scope Analytics and Advisor and must match `portfolios.id` (seed `"default"`). Implementation order: `TODO.md` section 12 (entity) after section 10 (opaque string scoping).
- Cash / FX / benchmark (§14): `cash_balance` + `AssetType.CASH` exposures; `fx_rates` + `base_currency` conversion; `benchmark_ticker` → Market fetch + Analytics `beta` / excess / TE. No automatic trades.
- Decision lifecycle (§15): `DecisionStatus` is on `journal_entries.status`; Advisor advise+persist stores `proposed` + optional `proposal_json` (metric refs) and `portfolio_id`. `POST /decisions/confirm` stores `accepted`; `POST /decisions/reject` stores `rejected`; subsequent `PATCH /journal/entries/{id}/outcome` stores `outcome_recorded`. `GET /decisions` lists entries newest-first with optional filters (`portfolio_id`, `status`, inclusive `start`/`end` on `date`). Confirm/reject/outcome/list paths do **not** mutate holdings. No automatic trades.
- Market intelligence (§16): `news_items` stores headlines for Advisor context; fetch is ticker- or portfolio-scoped (holding tickers). `AdvisorContextBuilder` loads recent headlines for portfolio holding tickers into `AdvisorContext.recent_news` (prompt insight only). `fundamentals_snapshots` stores PE/sector for Advisor context (upsert by ticker; optional `assets.sector` refresh). No LLM in Market; numeric prompt fields remain Analytics-owned.
- Alerts (§25): `alert_rules` + `alert_events` store notify-only thresholds and breach records (`portfolio_id`, `metric`, `operator`, `threshold`, `active`). Pure-Python evaluation lives in `pis.agents.analytics.alerts.AlertEvaluator` (drawdown, `sector_weight_max`, `cash_min`, sharpe vs snapshot / cash). HTTP: `GET/POST /alerts/rules`, `GET /alerts/events` (portfolio-scoped; see `docs/api.md`). Notifier/job scheduling follow later TODO items. **No** auto-rebalance or trade execution from alerts.
- Source of truth for implementation order and acceptance checks: `TODO.md` (section 3 for initial models; section 10 for multi-portfolio strings; section 12 for `portfolios` entity; section 14 for cash/FX/benchmark; section 15 for decision lifecycle; section 16 for news headlines and fundamentals snapshots; section 25 for alerts).
