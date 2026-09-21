# Agents

Per-agent contracts for Portfolio Intelligence System: inputs/outputs, injectable protocols, where to put fakes in tests, Market/Analytics LLM isolation, and Human-in-the-Loop (HITL) boundaries.

Cross-cutting rules (also in [`architecture.md`](architecture.md)):

- **Python = Math** — numbers live in Analytics (and DB snapshots), never in the LLM.
- **LLM = Insight** — Advisor synthesizes text from injected metrics + journal context.
- **HITL** — Advisor and Journal propose / remember only; they **must not mutate holdings**. Holdings change only via explicit portfolio CRUD (or future import/broker-confirm paths).
- **Market / Analytics** — **no LLM**: must not import or call LangChain / OpenAI / other LLM SDKs (`tests/test_agent_isolation_market_analytics.py`, `verify_gate.sh` isolation).

Package roots: `src/pis/agents/{market,analytics,advisor,journal}/`.

---

## Market

**Path:** [`src/pis/agents/market/`](../src/pis/agents/market/) — `MarketAgent` in [`agent.py`](../src/pis/agents/market/agent.py).

### Role

Fetch external market data and persist it. No proposals, no embeddings, **no LLM**.

### Input / output

| Operation | Input | Output / DB effect |
|-----------|--------|-------------------|
| `upsert_asset` | ticker, `AssetType`, optional currency/sector | `assets` row (unique ticker) |
| `fetch_and_store` | ticker, period (+ asset metadata) | upserts asset + OHLCV in `market_prices` |
| `fetch_benchmark_for_portfolio` | `portfolio_id`, period | OHLCV for `portfolios.benchmark_ticker` |
| `fetch_and_store_fx` | from/to currency, period | upserts `fx_rates` |
| `fetch_and_store_news` / `_for_portfolio` | ticker or portfolio_id, limit | upserts `news_items` |
| `fetch_and_store_fundamentals` | ticker | upserts `fundamentals_snapshots`; may refresh `assets.sector` |

Constructor injects optional fetchers; missing fetcher → `RuntimeError` on the corresponding fetch method.

### Protocols

| Protocol | Path | Method | Concrete / fake |
|----------|------|--------|-----------------|
| `PriceFetcher` | [`fetcher.py`](../src/pis/agents/market/fetcher.py) | `fetch_ohlcv(ticker, period) → list[OhlcvBar]` | `YFinancePriceFetcher`; tests: `FakePriceFetcher` in `tests/test_price_fetcher.py` |
| `FxFetcher` | [`fx_fetcher.py`](../src/pis/agents/market/fx_fetcher.py) | `fetch_fx_rates(from, to, period) → list[FxRateBar]` | `YFinanceFxFetcher`; tests: `_FakeFxFetcher` in `tests/test_market_fx.py` |
| `NewsFetcher` | [`news_fetcher.py`](../src/pis/agents/market/news_fetcher.py) | `fetch_headlines(ticker, limit)` | `FakeNewsFetcher` (same module) |
| `FundamentalsFetcher` | [`fundamentals_fetcher.py`](../src/pis/agents/market/fundamentals_fetcher.py) | `fetch_fundamentals(ticker)` | `FakeFundamentalsFetcher` (same module) |
| `BrokerPositionReader` | [`broker_reader.py`](../src/pis/agents/market/broker_reader.py) | `list_positions(account_id?) → list[BrokerPosition]` | `FakeBrokerPositionReader` (same module); live broker adapters later |

Inject fakes via `MarketAgent(session, price_fetcher=..., fx_fetcher=..., news_fetcher=..., fundamentals_fetcher=...)`. API wiring: `get_market_agent` in [`routes_market.py`](../src/pis/api/routes_market.py) (override in TestClient).

### Broker sync reader (§29) — read-only

`BrokerPositionReader` normalizes open broker positions (`ticker`, `quantity`, `avg_cost`, optional `currency` / `external_id`) for HITL preview → confirm against DB holdings. The protocol is **read-only**: no order placement, no broker writes, no holdings mutation. Inject `FakeBrokerPositionReader` in unit tests (`tests/test_broker_position_reader.py`).

Default wiring: `get_broker_position_reader()` in [`routes_brokers.py`](../src/pis/api/routes_brokers.py) reads `BROKER_PROVIDER` / credential knobs from [`Settings`](../src/pis/config.py) (see [configuration.md](configuration.md) and [`.env.example`](../.env.example)). `fake` (default) → empty `FakeBrokerPositionReader`. Any other name is **unsupported** until a live adapter ships: preview/confirm return **HTTP 400** with `unsupported broker_provider` in `detail` (never a silent empty fake). Live adapter credentials **must** come from env / Settings only — never hardcoded.

Diff (Python only, no LLM): `pis.services.broker_sync_diff.diff_broker_positions_vs_holdings` compares reader positions to portfolio holdings and returns a report (`would_create` / `would_update` / `would_delete` / `unchanged`) without writing. Apply via `apply_broker_sync` / API `POST /brokers/sync/confirm` (HITL only). Preview: `POST /brokers/sync/preview`. Neither path places orders.

#### Isolation — no trading methods (§29)

Public adapter surface is **`list_positions` only**. `BrokerPositionReader` / `FakeBrokerPositionReader` (and future live adapters) **must not** expose trading methods (order placement, trade execution, buy/sell). Enforced by `tests/test_broker_position_reader.py` (`dir()` / `inspect` public-API checks + AST scan of `broker_reader.py`). Sync confirm updates **PIS holdings** only — it never sends orders to a broker.

### Extended types (§27)

`upsert_asset` / `fetch_and_store` accept the full `AssetType` enum (`ETF`, `STOCK`, `BOND`, `CRYPTO`, `CASH`). Price fetch is **ticker-string based** via `PriceFetcher` — the adapter does not branch on type; callers pass the correct `asset_type` for catalog metadata.

### yfinance adapter limits (`YFinancePriceFetcher` / `YFinanceFxFetcher`)

Documented product/ops limits for the default Yahoo-backed adapters (inject a fake or another `PriceFetcher` in tests / alternate providers):

| Topic | Limit |
|-------|--------|
| Coverage | Best for liquid **stocks** and **ETFs**. **Crypto** often needs Yahoo-style tickers (e.g. `BTC-USD`, `ETH-USD`), not bare `BTC`. **Bonds**: individual ISINs/CUSIPs are poorly covered; prefer bond **ETF** tickers or accept empty/partial history. |
| `CASH` | Not a Yahoo price series. Portfolio cash uses `portfolios.cash_balance` / synthetic Analytics exposures — do not expect OHLCV from yfinance for `AssetType.CASH`. |
| Data quality | Unofficial, often **delayed**; gaps, splits/dividends quirks, and empty frames for unknown tickers. Not a licensed market-data feed. |
| API surface | `period` strings follow yfinance (`1d`, `5d`, `1mo`, `1y`, …). No options/futures/derivatives quotes in this tranche. |
| Reliability | Subject to rate limits, blocking, and Yahoo schema/column changes; production should tolerate empty bars and prefer injectable adapters. |
| HITL | Adapter is **read-only** market data — never places orders. |

### Isolation

Must not import LangChain / LLM SDKs. Enforced by `tests/test_market_agent_no_llm.py` and `tests/test_agent_isolation_market_analytics.py`.

### HITL

Market does not execute trades or change holding quantities. It only writes market/reference tables. `BrokerPositionReader` is likewise read-only (list positions only) — never a trading-methods API (see Isolation — no trading methods above).

---

## Analytics

**Path:** [`src/pis/agents/analytics/`](../src/pis/agents/analytics/) — pure functions in [`metrics.py`](../src/pis/agents/analytics/metrics.py); orchestration in [`agent.py`](../src/pis/agents/analytics/agent.py); alert evaluation in [`alerts.py`](../src/pis/agents/analytics/alerts.py) (`AlertEvaluator`); optional delivery in [`notifier.py`](../src/pis/agents/analytics/notifier.py) (`AlertNotifier`).

### Role

Compute portfolio risk/return metrics in Python (Pandas/NumPy) and persist `metrics_snapshot`. Evaluate notify-only alert rules (`AlertEvaluator`) against snapshots; optionally deliver via `AlertNotifier`. **No LLM.**

### Input / output

| Operation | Input | Output / DB effect |
|-----------|--------|-------------------|
| `compute_and_persist` | `portfolio_id`, optional `rolling_window`, optional `benchmark_returns` | Inserts `metrics_snapshot` (sharpe, drawdown, `exposures_json`, hhi, beta, `extended_json`) |
| `latest_snapshot` | `portfolio_id` | Latest row or `None` |
| `list_snapshots` | `portfolio_id`, optional time range, optional `limit`/`offset`/`newest_first` | Time-ordered snapshots (`limit=None` = unpaged, used by export) |
| `AlertEvaluator.evaluate` | `portfolio_id`, optional `snapshot` | Compares active rules (`drawdown`, `sector_weight_max`, `cash_min`, `sharpe`) to snapshot / `cash_balance`; inserts `alert_events` on breach only; may call `AlertNotifier` |

Reads holdings + `market_prices` (and related portfolio context used by the API/analytics path). Holding OHLCV is loaded in **one** `SELECT` with `asset_id IN (...)` (`AnalyticsAgent._load_market_prices_by_asset_id`) — not one query per holding. Metric formulas are unchanged (Python/Pandas). `AlertEvaluator` reads `alert_rules` + latest/`provided` `metrics_snapshot` (+ `portfolios.cash_balance` for `cash_min`); writes `alert_events` when a threshold matches; then may notify via injected/`get_alert_notifier()` (`stub` default = persist only; `log` / `webhook` / `email` — see [`configuration.md`](configuration.md)). Email SMTP **fails closed** if STARTTLS fails (no cleartext send unless `ALERT_SMTP_ALLOW_INSECURE=true`). Webhook POSTs require **https** and refuse private / link-local / loopback URLs. Does **not** mutate `holdings`. **Notify, don’t trade** — no orders, no auto-rebalance. Code defaults such as `DEFAULT_ROLLING_WINDOW` and metric knobs are documented in [`configuration.md`](configuration.md) (not env).

Typed domain errors from `metrics.py` (`MissingFxRateError`, `EmptySeriesError`, `BenchmarkAbsentError`, `ZeroMarketValueError`) propagate from `compute_and_persist` when FX/series inputs cannot support a compute. Invested market value of zero (or non-positive) is guarded **before** dividing by `weights.sum()` in `_load_inputs` — it raises `ZeroMarketValueError`, not `ZeroDivisionError`. HTTP `POST /analytics/metrics/{id}/compute` maps those to **422** (see [`api.md`](api.md)); they are not silent nulls on the write path.

### Exposures (`exposures_json`, §27)

`compute_exposures` / `AnalyticsAgent.compute_and_persist` persist:

| Key | Meaning |
|-----|---------|
| `by_asset` | Weight by ticker (unchanged) |
| `by_sector` | Weight by `assets.sector` (unchanged; cash → sector `Cash`) |
| `by_type` | Weight by `AssetType` string (`ETF`, `STOCK`, `BOND`, `CRYPTO`; cash → `CASH`) |

ETF/STOCK portfolios keep the same `by_asset` / `by_sector` behavior; `BOND` / `CRYPTO` only add keys under `by_type`. Missing `type` on a holdings frame defaults to `Unknown` (tests / legacy callers). Sector-weight alerts still read `by_sector` only.

### Protocols

| Protocol | Path | Role |
|----------|------|------|
| `AlertNotifier` | [`notifier.py`](../src/pis/agents/analytics/notifier.py) | Optional breach delivery after `alert_events` insert; inject fakes in tests (`RecordingAlertNotifier` / stub). Email channel requires STARTTLS (fail closed unless `ALERT_SMTP_ALLOW_INSECURE`). Webhook channel requires https and refuses private/link-local URLs |

Otherwise no external I/O for math. Tests use DB fixtures and synthetic price series; assert golden numbers from `metrics.py`. Do not inject LLM runnables here.

### Isolation

Same as Market: zero LangChain/LLM imports under `src/pis/agents/analytics/` (`tests/test_agent_isolation_market_analytics.py`).

### HITL

Analytics is math-only. It never places orders or changes holdings. Alert evaluation is **notify, don’t trade**: breached rules create `alert_events` only (optional notifier). HTTP list/create: `GET/POST /alerts/rules`, `GET /alerts/events` (portfolio-scoped; see [`api.md`](api.md)).

---

## Advisor

**Path:** [`src/pis/agents/advisor/`](../src/pis/agents/advisor/) — [`agent.py`](../src/pis/agents/advisor/agent.py), context [`context.py`](../src/pis/agents/advisor/context.py), schema [`schema.py`](../src/pis/agents/advisor/schema.py), LLM factory [`llm.py`](../src/pis/agents/advisor/llm.py).

### Role

Synthesize a structured **textual** recommendation (`AdvisorProposal`) from Analytics/DB metrics + journal similarity (+ optional news in context). Proposals only — **HITL; no trade execution; must not mutate holdings.**

### Input / output

| Operation | Input | Output / DB effect |
|-----------|--------|-------------------|
| `advise` | `portfolio_id`, `query_text`, `journal_top_k`, `persist` | `AdvisorProposal` (`proposal`, `rationale`, `metric_references`, `confidence`). If `persist=True`, may write a `journal_entries` row with `status=proposed` + `proposal_json` — **never** changes holding quantities |

Prompt text is built by `format_advisor_prompt`; numeric fields must come only from `AdvisorContext` (Analytics/DB), not from LLM recalculation. Similar journal memory in that context is loaded with `JournalAgent.search_similar(..., portfolio_id=)` for the advised book only — other portfolios’ decisions (and unscoped/legacy rows) are not included in the prompt (`tests/test_advisor_context_journal_scope.py`). Public API must not expose `execute_trade` / order methods (`tests/test_advisor_hitl.py`).

LLM output is parsed fail-closed (§32.3): OpenAI chat is requested in **JSON mode** (`response_format=json_object`); markdown code fences are stripped before `json.loads`. Unparseable text raises `AdvisorJsonParseError` (HTTP **502** on `POST /advisor/advise`). JSON that fails `AdvisorProposal` (`pydantic.ValidationError`) raises `AdvisorProposalValidationError` (HTTP **422**). Neither case is a 500, and neither persists a journal row or mutates holdings.

After a valid parse, Advisor **post-validates** `metric_references` against Analytics metrics in `AdvisorContext` (`filter_metric_references` in [`schema.py`](../src/pis/agents/advisor/schema.py)). A citation is kept only when its name exists in the context catalog (snapshot scalars plus one level of `exposures_json` / `extended_json`) **and** its value matches the Analytics number (numeric-tolerant). Invented names or mismatched values are **dropped** from the returned (and persisted) proposal and flagged on `AdvisorAgent.last_dropped_metric_references`. Python remains the source of numbers; the LLM cannot inject fabricated metrics into structured citations.

### Protocols / injectables

| Surface | Path | Role |
|---------|------|------|
| `SupportsInvoke` / LangChain `Runnable` | ctor `llm=` | Mockable chat; production via `get_llm()` |
| `static_json_llm(payload)` | [`agent.py`](../src/pis/agents/advisor/agent.py) | Fixed JSON stub for tests / no-key default |
| `parse_advisor_proposal` / `strip_json_fence` | [`agent.py`](../src/pis/agents/advisor/agent.py) | Fence strip + JSON/schema parse; typed `AdvisorJsonParseError` / `AdvisorProposalValidationError` |
| `filter_metric_references` / `analytics_metric_catalog` | [`schema.py`](../src/pis/agents/advisor/schema.py) | Post-validate citations against Analytics context; drop invented / mismatched numbers |
| `get_llm()` | [`llm.py`](../src/pis/agents/advisor/llm.py) | `stub` (default) or `openai` (needs `OPENAI_API_KEY`, **JSON mode**); missing key → stub |
| `ContextBuilder` | protocol in `agent.py`; default `AdvisorContextBuilder` | Inject fake context in unit tests |
| `JournalAgent` | optional `journal_agent=` | Persistence + retrieval; inject with `FakeEmbeddingProvider` |

API: `get_advisor_agent` in [`routes_advisor.py`](../src/pis/api/routes_advisor.py) — override dependency or pass `static_json_llm` / mocked agent in tests.

### Isolation

Advisor **may** use LangChain. Market and Analytics must remain free of Advisor/LLM imports.

### HITL (Advisor)

- Returns proposals only; confirm/reject/outcome are separate decision/journal paths.
- **Must not mutate holdings** (quantity / avg_cost). Advise + optional `proposed` journal row are memory/insight only.
- Numbers in prompts and `metric_references` are supplied from Analytics/DB context — LLM must not invent metrics. After parse, citations that do not match context metrics are **dropped** (not shown as Analytics facts).

---

## Journal

**Path:** [`src/pis/agents/journal/`](../src/pis/agents/journal/) — [`agent.py`](../src/pis/agents/journal/agent.py), embeddings [`embeddings.py`](../src/pis/agents/journal/embeddings.py).

### Role

Vector memory for decisions: embed text, store/search/list entries, update outcomes / lifecycle status. **Must not mutate holdings.**

### Input / output

| Operation | Input | Output / DB effect |
|-----------|--------|-------------------|
| `save_entry` | decision, reasoning_text, optional outcome/status/`proposal_json`/`portfolio_id` | Inserts `journal_entries` with embedding |
| `list_entries` | optional portfolio/status/date filters, optional `limit`/`offset` | Newest-first list (read-only; `limit=None` = unpaged, used by export) |
| `search_similar` | `query_text`, `top_k`, optional `portfolio_id` / `portfolio_ids` (+ `include_unscoped`) | Cosine nearest neighbors via PGVector. API search scopes by owned portfolios when multi-user; Advisor context always passes the advised `portfolio_id` (no cross-book memory in the prompt) |
| `update_outcome` | `entry_id`, `outcome_json` | Updates outcome; sets status toward `outcome_recorded` |

Confirm / reject API routes (`POST /decisions/confirm`, `POST /decisions/reject`) call Journal save with `accepted` / `rejected` and assert holdings fingerprints unchanged. The fingerprint is **portfolio-scoped** (`WHERE holdings.portfolio_id = …`, default book when the body omits `portfolio_id`) — the same pattern as `AlertEvaluator._holdings_fingerprint` — not a scan of every holding row.

### Protocols

| Protocol | Path | Method | Concrete / fake |
|----------|------|--------|-----------------|
| `EmbeddingProvider` | [`embeddings.py`](../src/pis/agents/journal/embeddings.py) | `dimensions` + `embed(text) → list[float]` | `FakeEmbeddingProvider` (default); `OpenAIEmbeddingProvider`; factory `get_embedding_provider()` (`fake` \| `openai`) |

Inject via `JournalAgent(session, embedding_provider=FakeEmbeddingProvider())` or override `get_journal_agent` / `EMBEDDING_PROVIDER=fake` in API tests. Dimension must match `journal_entries.embedding` / `EMBEDDING_DIMENSIONS` (see [`schema.md`](schema.md)).

### Isolation

Journal uses embeddings (fake or OpenAI), not Market/Analytics math. Do not move numeric portfolio calculations into embedding or LLM paths.

### HITL (Journal)

- Stores what the human (or Advisor with `persist`) recorded — proposal, accept, reject, outcome.
- **Must not mutate holdings.** Status and `outcome_json` updates are journal-only.
- There is no journal method that places orders or adjusts quantities.

---

## Test injection cheat-sheet

| Dependency | Typical fake / stub | Injection point |
|------------|---------------------|-----------------|
| Prices | `FakePriceFetcher` (`tests/test_price_fetcher.py`) | `MarketAgent(..., price_fetcher=)` |
| FX | `_FakeFxFetcher` (`tests/test_market_fx.py`) | `MarketAgent(..., fx_fetcher=)` |
| News | `FakeNewsFetcher` | `MarketAgent(..., news_fetcher=)` |
| Fundamentals | `FakeFundamentalsFetcher` | `MarketAgent(..., fundamentals_fetcher=)` |
| Broker positions | `FakeBrokerPositionReader` (`broker_reader.py`) | inject into `broker_sync_diff` / tests |
| Embeddings | `FakeEmbeddingProvider` | `JournalAgent(..., embedding_provider=)` or `EMBEDDING_PROVIDER=fake` |
| LLM | `static_json_llm({...})` or MagicMock agent | `AdvisorAgent(..., llm=)` / FastAPI `dependency_overrides` |

Prefer fakes over live yfinance/OpenAI in unit tests. Integration tests may use Docker DB with fakes still injected for external I/O.
