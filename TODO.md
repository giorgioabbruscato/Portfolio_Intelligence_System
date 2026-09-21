# Portfolio Intelligence System — MVP + Product Roadmap

Ordine: Schema → Code → Test → Integration.  
Filosofia: Python = Math, LLM = Insight, Human-in-the-Loop, Memory First.  
Stack backend: Python 3.11, FastAPI, Pandas, SQLAlchemy, LangChain, PostgreSQL + TimescaleDB + PGVector.  
Stack UI: React + TypeScript (Vite SPA in `frontend/`), design system `DESIGN.md` — non Jinja. FE display-only su numeri da Analytics; nessun trade/esecuzione.

Sezioni **0–11**: MVP + usabilità + multi-portfolio + hardening (completate; dashboard Jinja MVP legacy da deprecare in §17).  
Sezioni **12–16**: feature product chiuse (portfolio entity, analytics depth, cash/FX/benchmark, decision lifecycle, …). Nessun task di esecuzione ordini/trade automatici; Advisor e decisioni restano proposta/memoria only.  
Sezione **17**: Product UI (React SPA) — chiusa.  
Sezioni **24–31**: documentazione di sistema (§24), feature (§25–§30), **§31 Documentazione end-user** — chiuse.  
Sezione **32**: Security & quality hardening (post-audit/review) — aperta.  
Sezioni **24+**: **Obbligo documentazione (§24+):** ogni task checklist deve aggiornare i docs rilevanti (`docs/architecture.md`, `docs/schema.md`, `docs/api.md`, `docs/agents.md`, `docs/configuration.md`, `docs/user-guide.md`, `README.md` / `README_SETUP.md`, `.env.example` se nuovi knobs) e la **Verifica** deve includere l’allineamento docs. **Da §27 in poi:** ogni item che cambia UX/UI/API usabile dall’utente deve aggiornare anche la guida end-user (`docs/user-guide.md`); se il file non esiste ancora, creare/estendere la sezione pertinente nell’item stesso. Non marcare `- [x]` se il codice cambia comportamento/API/schema/config (o superficie utente) senza docs aggiornati.

---

## 0. Bootstrap progetto

- [x] Creare struttura cartelle: `src/pis/` (package), `tests/`, `docker/`, `scripts/`
  - Verifica: `ls` mostra le cartelle; package importabile dopo setup
- [x] Aggiungere `src/pis/__init__.py` con versione package (`__version__`)
  - Verifica: `python -c "from pis import __version__; print(__version__)"`
- [x] Creare `pyproject.toml` (Python 3.11) con dipendenze core: sqlalchemy, pandas, fastapi, uvicorn, pydantic-settings, pytest, httpx
  - Verifica: `pip install -e ".[dev]"` completa senza errori
- [x] Creare `.env.example` con placeholder (`DATABASE_URL`, `OPENAI_API_KEY`, ecc.) e `.gitignore` (`.env`, `__pycache__`, `.venv`, `.DS_Store`)
  - Verifica: `.env` non è tracciato da git; `.env.example` sì
- [x] Configurare pytest (`tests/conftest.py` minimo + marker se serve)
  - Verifica: `pytest -q` esegue almeno un smoke test che passa

---

## 1. Setup infrastruttura (Docker Compose)

- [x] Scrivere `docker-compose.yml` con servizio Postgres basato su immagine TimescaleDB compatibile con PGVector (o immagine che espone entrambe le estensioni)
  - Verifica: `docker compose config` valida il file
- [x] Aggiungere `docker/init/01_extensions.sql` che esegue `CREATE EXTENSION IF NOT EXISTS timescaledb;` e `CREATE EXTENSION IF NOT EXISTS vector;`
  - Verifica: dopo `docker compose up -d`, `\dx` in psql elenca `timescaledb` e `vector`
- [x] Configurare variabili compose (`POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`), porta host, volume persistente, healthcheck
  - Verifica: `docker compose ps` mostra stato healthy
- [x] Documentare in commento/README breve: avvio (`docker compose up -d`), stop, reset volume
  - Verifica: un secondo avvio riusa il volume senza errori

---

## 2. Configurazione connessione DB (Python + SQLAlchemy)

- [x] Implementare `src/pis/config.py` con `Settings` (pydantic-settings) che legge `DATABASE_URL` da `.env`
  - Verifica: test unitario con env mock → URL atteso
- [x] Implementare `src/pis/db/engine.py`: `create_engine` + `sessionmaker` (sync per MVP)
  - Verifica: test di integrazione apre una connessione e esegue `SELECT 1`
- [x] Implementare `src/pis/db/session.py` con context manager / generator `get_session()` riusabile
  - Verifica: test che apre/chiude sessione senza leak (session chiusa dopo `with`)
- [x] Esporre helper `check_db_ready()` usato da healthcheck applicativo
  - Verifica: con Docker up → `True`; con URL errato → `False` o eccezione gestita

---

## 3. Creazione modelli dati (SQLAlchemy)

- [x] Definire enum `AssetType` (`ETF`, `STOCK`) in `src/pis/models/enums.py`
  - Verifica: test serializzazione/deserializzazione valori enum
- [x] Modello `Asset`: `id`, `ticker`, `type`, `currency`, `sector` → tabella `assets`
  - Verifica: CRUD round-trip (insert → select per ticker)
- [x] Modello `Holding`: `asset_id`, `quantity`, `avg_cost`, `updated_at` → tabella `holdings` (FK a `assets`)
  - Verifica: insert holding collegata ad asset; cascade/FK rispettati
- [x] Modello `MarketPrice`: time, asset_id, OHLCV → tabella `market_prices` (TimescaleDB)
  - Verifica: insert barre OHLCV; query per `asset_id` + range temporale
- [x] Script/migrazione che converte `market_prices` in hypertable TimescaleDB (`create_hypertable`)
  - Verifica: query catalogo TimescaleDB conferma hypertable
- [x] Modello `JournalEntry` (PGVector): `id`, `date`, `decision`, `reasoning_text`, `embedding`, `outcome_json`
  - Verifica: insert con vettore fittizio; select per id
- [x] Modello `MetricsSnapshot` (TimescaleDB): `time`, `portfolio_id`, `sharpe`, `drawdown`, `exposures_json`
  - Verifica: insert snapshot; query ultimo snapshot per `portfolio_id`
- [x] Setup Alembic (o migration iniziale equivalente) che crea tutte le tabelle dallo schema
  - Verifica: DB vuoto + `alembic upgrade head` → tutte le tabelle presenti

---

## 4. MarketAgent (scarico dati prezzi)

- [x] Definire interfaccia `PriceFetcher` (protocol/ABC) in `src/pis/agents/market/`
  - Verifica: test con fake fetcher iniettato
- [x] Implementare adapter concreto (es. yfinance) dietro l’interfaccia; nessun LLM
  - Verifica: test con mock della libreria esterna → DataFrame/lista OHLCV attesa
- [x] Implementare `MarketAgent.upsert_asset(ticker, type, ...)` che crea asset se assente
  - Verifica: doppia chiamata non duplica ticker (unique constraint)
- [x] Implementare `MarketAgent.fetch_and_store(ticker, period)` → persiste in `market_prices`
  - Verifica: mock fetcher + DB → N righe OHLCV con `asset_id` corretto
- [x] Aggiungere entrypoint CLI/script `scripts/fetch_prices.py` (ticker, period)
  - Verifica: dry-run o test che invoca lo script con fetcher mock e exit code 0
- [x] Test di regressione: MarketAgent non importa / non chiama moduli LLM
  - Verifica: assertion su grafo import o mock che fallisce se LLM viene toccato

---

## 5. AnalyticsAgent (calcoli finanziari puri)

- [x] Implementare funzioni pure in `src/pis/agents/analytics/metrics.py`: returns, volatility
  - Verifica: fixture prezzi noti → valori golden (tolleranza float)
- [x] Implementare Sharpe e max drawdown (stesso modulo, solo Pandas/NumPy)
  - Verifica: serie sintetica → Sharpe/drawdown attesi; serie vuota → errore tipizzato o risultato documentato
- [x] Implementare calcolo exposures (pesi per asset/settore) da holdings + prezzi
  - Verifica: portfolio fixture → `exposures_json` atteso
- [x] Implementare `AnalyticsAgent.compute_and_persist(portfolio_id)` → scrive `metrics_snapshot`
  - Verifica: dopo run, ultimo snapshot in DB ha sharpe/drawdown/exposures coerenti
- [x] Garantire zero dipendenze LLM/LangChain in AnalyticsAgent
  - Verifica: test import isolation / no optional LLM imports

---

## 6. JournalAgent (memoria vettoriale)

- [x] Definire interfaccia `EmbeddingProvider` (protocol/ABC); implementazione LangChain/provider via `.env`
  - Verifica: fake provider restituisce vettore a dimensione fissa
- [x] Implementare `JournalAgent.save_entry(decision, reasoning_text, outcome_json)` → embedding + insert `journal_entries`
  - Verifica: mock embedding → riga in DB con `embedding` non null
- [x] Implementare `JournalAgent.search_similar(query_text, top_k)` via similarità PGVector
  - Verifica: due entry distinte; query vicina alla prima → top-1 = entry attesa
- [x] Persistere `outcome_json` aggiornabile dopo decisione utente (update esito)
  - Verifica: update outcome → select riflette nuovo JSON
- [x] Test integrazione: save + search su DB con estensione `vector` attiva
  - Verifica: pytest integration marker verde con Docker up

---

## 7. AdvisorAgent (LLM per raccomandazioni)

- [x] Definire schema output strutturato (Pydantic): proposta testuale, rationale, riferimenti a metriche (numeri solo in input)
  - Verifica: validazione schema con payload di esempio
- [x] Implementare retrieval contesto: holdings + ultimo `metrics_snapshot` + `JournalAgent.search_similar`
  - Verifica: test con DB fixture → prompt context contiene metriche Python-calcolate
- [x] Implementare `AdvisorAgent.advise(...)` con LangChain + LLM mockabile; sola sintesi/raccomandazione
  - Verifica: mock LLM → risposta conforme allo schema
- [x] Enforce Human-in-the-Loop: nessun metodo esegue trade/ordini; solo proposta
  - Verifica: API pubblica Agent non espone `execute_trade` / side-effect su `holdings`
- [x] Test: numeri nel prompt provengono da Analytics (inject metrics note); LLM non ricalcola
  - Verifica: assertion sul contenuto del prompt passato al mock

---

## 8. Setup API (FastAPI) e Dashboard base

- [x] Creare app FastAPI in `src/pis/api/main.py` con lifespan (engine/settings)
  - Verifica: `TestClient` → app si avvia
- [x] Endpoint `GET /health` che usa `check_db_ready()`
  - Verifica: TestClient → 200 con DB up; body con status
- [x] Endpoint CRUD leggero: list/get assets e holdings
  - Verifica: TestClient + DB test → 200 e payload atteso
- [x] Endpoint `POST /market/fetch` (ticker, period) → MarketAgent
  - Verifica: mock MarketAgent → 202/200 e chiamata agent verificata
- [x] Endpoint `GET /analytics/metrics/{portfolio_id}` → ultimo snapshot / compute
  - Verifica: fixture metrics → JSON con sharpe, drawdown, exposures
- [x] Endpoint `POST /advisor/advise` → AdvisorAgent (proposta only)
  - Verifica: mock Advisor → 200 con schema proposta; holdings invariati
- [x] Endpoint `POST /journal/entries` e `GET /journal/search` → JournalAgent
  - Verifica: TestClient mock embedding → save + search ok
- [x] Endpoint `POST /decisions/confirm` che salva decisione utente nel journal (HITL)
  - Verifica: conferma non modifica quantità holdings; crea `journal_entries`
- [x] Dashboard base (Jinja2 o static): vista holdings + metrics + form conferma proposta
  - Verifica: `GET /` o `/dashboard` → 200 HTML; link/form presenti
- [x] Test e2e mockato: fetch → analytics → advise → confirm → journal search
  - Verifica: un solo test integrazione con dependency overrides copre il flusso Data → Analytics → Advisor → Journal

---

## Definition of Done (MVP)

- [x] `docker compose up -d` + `pytest` (unit + integration) verdi
- [x] Flusso documentato in `docs/architecture.md` realizzabile via API senza esecuzione automatica di trade
- [x] Nessun calcolo numerico delegato all’LLM; embeddings solo per memoria journal

---

## 9. Usabilità end-to-end (post-MVP)

Obiettivo: con `.env` e DB up, creare holdings via API, fetch → metrics → advise (LLM o stub) → confirm → outcome → journal search. Nessun trade automatico.

### 9.1 Documentazione prodotto

- [x] Creare `README.md` con filosofia (4 punti), install (`pip install -e ".[dev]"`), avvio DB, migrazioni, `uvicorn pis.api.main:app`, URL `/dashboard`
  - Verifica: un lettore nuovo può avviare API + dashboard seguendo solo `README.md`
- [x] Documentare in `README.md` il flusso HITL via API (fetch → metrics → advise → confirm → journal search) e rimando a `README_SETUP.md` per dettagli Docker
  - Verifica: tabella o lista endpoint con method/path; nessun endpoint trade/order citato come feature
- [x] Aggiornare `pyproject.toml` `readme` (o nota) se serve; `.env.example` resta allineato alle nuove chiavi della sezione 9
  - Verifica: `.env.example` elenca le variabili usate da embeddings/LLM senza secret reali

### 9.2 CRUD assets / holdings (write path HITL-safe)

- [x] Aggiungere schemi Pydantic create/update per asset e holding in `src/pis/api/schemas.py`
  - Verifica: validazione payload di esempio (ticker, quantity, avg_cost) ok; quantity negativa → errore
- [x] Implementare `POST /assets`, `PATCH /assets/{id}`, `DELETE /assets/{id}` in `routes_portfolio.py`
  - Verifica: TestClient create → get → patch → delete; ticker duplicato → 4xx
- [x] Implementare `POST /holdings`, `PATCH /holdings/{id}`, `DELETE /holdings/{id}`
  - Verifica: TestClient crea holding collegata ad asset; update quantity; delete; FK asset assente → 4xx
- [x] Garantire che `POST /advisor/advise` e `POST /decisions/confirm` non mutino quantità holdings (regressione)
  - Verifica: test esistente/esteso: count + quantity invariati dopo advise/confirm
- [x] Nessun endpoint `/trade`, `/order`, `execute_trade`
  - Verifica: grep routes: nessuna route di esecuzione ordini

### 9.3 Embedding provider reale

- [x] Estendere `get_embedding_provider` in `src/pis/agents/journal/embeddings.py`: `fake` | `openai`
  - Verifica: `fake` invariato; `openai` senza key → errore chiaro tipizzato/documentato
- [x] Implementare adapter OpenAI dietro `EmbeddingProvider` (dimensione allineata a `EMBEDDING_DIMENSIONS`)
  - Verifica: unit test con mock HTTP/SDK → vettore di lunghezza attesa
- [x] Wire API journal/decisions: usare factory da settings invece di `FakeEmbeddingProvider()` hardcoded
  - Verifica: con `EMBEDDING_PROVIDER=fake` i test API journal restano verdi
- [x] Documentare in `docs/schema.md` (nota) allineamento dimensione embedding ↔ colonna PGVector
  - Verifica: nota presente; mismatch documentato come responsabilità del provider

### 9.4 LLM Advisor reale (mockabile)

- [x] Aggiungere setting `llm_provider` / model name in `src/pis/config.py` + `.env.example`
  - Verifica: test settings con env mock → valori attesi; default sicuro senza key
- [x] Aggiungere dipendenza chat (es. `langchain-openai`) in `pyproject.toml`
  - Verifica: `pip install -e ".[dev]"` ok
- [x] Implementare factory LLM in `src/pis/agents/advisor/`: OpenAI se key/provider; altrimenti `static_json_llm` stub
  - Verifica: senza key → stub; con mock LLM → `AdvisorProposal` valido
- [x] Aggiornare `routes_advisor.py` per usare la factory (dependency override nei test invariato)
  - Verifica: TestClient advise 200; holdings invariati; test prompt-metrics non regredisce

### 9.5 Outcome journal via API

- [x] Endpoint `PATCH /journal/entries/{id}/outcome` che chiama `JournalAgent.update_outcome`
  - Verifica: TestClient save entry → patch outcome → get/search riflette nuovo `outcome_json`
- [x] Schema request con `outcome_json` (oggetto JSON); 404 se id assente
  - Verifica: id inesistente → 404; body invalido → 422

### 9.6 Dashboard azioni minime

- [x] Form upsert holding sulla dashboard (ticker/quantity/avg_cost → API write)
  - Verifica: `GET /dashboard` 200; form presente; submit (TestClient o check markup + route) crea/aggiorna holding
- [x] Bottone/azione “Advise” che chiama `POST /advisor/advise` e mostra proposta testuale
  - Verifica: markup/script presente; response proposta renderizzata o mostrata senza mutare holdings
- [x] UI leggera search journal (`GET /journal/search`) sulla dashboard
  - Verifica: input query + risultati (o area risultati) presenti in HTML/JS

### 9.7 Definition of Done (usabilità)

- [x] `pytest -q` e `pytest -m integration` verdi con provider `fake` / LLM stub
  - Verifica: CI locale senza `OPENAI_API_KEY` passa
- [x] Flusso manuale documentato in `README.md` (stub o con key opzionale)
  - Verifica: sezione “Quick start end-to-end” nel README

---

## 10. Multi-portfolio reale

- [x] Aggiornare `docs/schema.md`: `portfolio_id` su `holdings` (e regole FK/default)
  - Verifica: schema doc allineato al modello previsto
- [x] Migrazione Alembic: colonna `portfolio_id` su `holdings` (default `"default"` per row esistenti)
  - Verifica: `alembic upgrade head` su DB di test; row legacy hanno portfolio_id
- [x] Modello SQLAlchemy `Holding` + filtri Analytics per `portfolio_id` in `compute_and_persist`
  - Verifica: due portfolio fixture → snapshot/exposures isolati per id
- [x] API portfolio-scoped: list/create holdings con `portfolio_id`; metrics/advise usano lo stesso id
  - Verifica: TestClient holdings del portfolio A non appaiono in B; metrics A ≠ mix di B

---

## 11. Hardening

- [x] GitHub Actions: job con Postgres service (o compose) + `pytest` unit; optional integration
  - Verifica: workflow file presente; push/PR trigger documentato
- [x] Pin o lock dipendenze riproducibili (`pyproject` pins o lockfile)
  - Verifica: install pulito da lock/pins documentato in README
- [x] Tooling qualità minimo: ruff (e/o mypy) in dev extras + comando documentato
  - Verifica: `ruff check src tests` (o equiv.) esegue senza crash sul tree attuale
- [x] Auth API-key minima (header) su write/advise; `/health` pubblico
  - Verifica: senza key → 401 sulle route protette; con key → 200; health senza key ok
- [x] Script/job schedulato documentato per `scripts/fetch_prices.py` (cron example o compose profile)
  - Verifica: README o `scripts/` con esempio cron/compose; dry-run o test exit 0 invariato

---

## 12. Entità Portfolio (fondamenta dati)

Obiettivo: sostituire `portfolio_id` opaco con una tabella `portfolios` reale (nome, valuta base, cash). Nessun trade automatico.

- [x] Aggiornare `docs/schema.md`: tabella `portfolios` (`id`, `name`, `base_currency`, `cash_balance`, `created_at`) e relazione con `holdings` / `metrics_snapshot`
  - Verifica: schema doc descrive PK, default seed `default`, e regole FK o allineamento id string
- [x] Modello SQLAlchemy `Portfolio` in `src/pis/models/` + enum/tipi coerenti
  - Verifica: CRUD round-trip (insert → select per id/name)
- [x] Migrazione Alembic: crea `portfolios`, seed riga `default`, allinea `holdings.portfolio_id` / `metrics_snapshot.portfolio_id` (FK o vincolo documentato)
  - Verifica: `alembic upgrade head` su DB di test; holdings legacy restano sotto portfolio `default`
- [x] Schemi Pydantic + CRUD API in `src/pis/api/`: `GET/POST /portfolios`, `GET/PATCH/DELETE /portfolios/{id}`
  - Verifica: TestClient create → list → patch → delete; delete portfolio con holdings → 4xx o cascade documentato
- [x] Wire metrics/advise/holdings al portfolio esistente (404 se id assente)
  - Verifica: metrics/advise su portfolio inesistente → 404; su `default` invariati
- [x] UI portfolio switcher reale: vedi §17.3 / §17.7 (React; dipende da CRUD `/portfolios` sopra)
  - Verifica: dopo API portfolios, switcher SPA elenca portfolio e filtra holdings/metrics

---

## 13. Analytics & risk depth (Python only)

Obiettivo: metriche ricche calcolate solo in Analytics (Pandas/NumPy). Nessun LLM. Isolamento: skill `.cursor/skills/agent-isolation-check/`.

- [x] Funzioni pure in `src/pis/agents/analytics/`: equity curve / cumulative returns da prezzi + holdings
  - Verifica: fixture prezzi noti → serie equity golden (tolleranza float)
- [x] Rolling Sharpe e rolling volatility (finestra configurabile)
  - Verifica: serie sintetica → valori attesi; serie troppo corta → errore tipizzato o risultato documentato
- [x] Matrice di correlazione tra holdings (returns)
  - Verifica: due asset sintetici correlati → coefficiente ≈ atteso
- [x] Beta vs benchmark ticker (returns portfolio vs benchmark)
  - Verifica: fixture → beta golden; benchmark assente → errore/422 documentato
- [x] Concentration (HHI) e contribution to return/risk per asset
  - Verifica: portfolio fixture → HHI e contributi coerenti con pesi
- [x] Persistere metriche estese: estendere `metrics_snapshot` e/o tabella collegata Timescale; `AnalyticsAgent.compute_and_persist` le scrive
  - Verifica: dopo run, ultimo snapshot (o row collegata) contiene campi nuovi non null dove applicabile
- [x] Endpoint `GET /analytics/metrics/{portfolio_id}/history` (range temporale) + eventuale detail correlazione/beta
  - Verifica: TestClient → JSON con serie/snapshot; numeri da DB/Analytics non da LLM
- [x] Regressione: AnalyticsAgent non importa / non chiama LLM
  - Verifica: test isolation import verde

---

## 14. Benchmark, cash e multi-currency

Obiettivo: cash sul portfolio, FX verso `base_currency`, benchmark configurabile. Market/Analytics solo Python; nessun trade.

- [x] Supporto cash: campo `cash_balance` su `portfolios` e/o `AssetType.CASH`; exposures includono cash
  - Verifica: portfolio con cash + holdings → pesi sommano a ~1; cash in `exposures_json`
- [x] Modello/fetch FX: tassi (es. tabella o serie) + conversione prezzi/holdings a `base_currency` in Analytics
  - Verifica: holding in valuta diversa → valore convertito golden; FX mancante → errore tipizzato
- [x] Campo `benchmark_ticker` (o FK asset) su `portfolios`; MarketAgent può fetchare il benchmark
  - Verifica: set benchmark → fetch store OHLCV; metrics usano quel ticker
- [x] Metriche vs benchmark in Analytics: excess return, tracking error (Python)
  - Verifica: fixture portfolio+benchmark → excess/TE attesi
- [x] API: patch portfolio per cash/benchmark/base_currency; metrics response include campi relativi
  - Verifica: TestClient patch → get metrics riflette benchmark/cash
- [x] Documentare in `docs/schema.md` cash + FX + benchmark
  - Verifica: nota schema allineata ai modelli
- [x] UI display cash / benchmark / base_currency: vedi §17.7 (React SPA)
  - Verifica: overview/metrics SPA mostrano campi da API portfolio/metrics

---

## 15. Decision lifecycle (HITL completo)

Obiettivo: ciclo advise → accept/reject → outcome senza mutare holdings. Nessun `/trade` / `execute_trade`.

- [x] Schema stati decisione: `proposed` | `accepted` | `rejected` | `outcome_recorded` (enum + doc in `docs/schema.md`)
  - Verifica: serializzazione enum; valori invalidi rifiutati
- [x] Collegare proposta Advisor a `journal_entries` (campo `status`, opz. `proposal_json` / ref metrics)
  - Verifica: dopo advise+persist (o confirm path), entry ha status `proposed` o equivalente documentato
- [x] Endpoint `POST /decisions/reject` → journal status `rejected`; **non** muta holdings
  - Verifica: TestClient reject → entry rejected; quantity holdings invariate
- [x] Estendere confirm: status `accepted`; outcome successivo → `outcome_recorded` via PATCH outcome esistente
  - Verifica: accept → outcome patch → status finale; holdings invariati
- [x] Endpoint `GET /decisions` o `/journal/timeline` (filtro portfolio, status, range date)
  - Verifica: TestClient lista ordinata; filtri status funzionano
- [x] UI Accept / Reject / outcome / timeline: vedi §17.5 / §17.7 (React SPA)
  - Verifica: azioni SPA presenti; reject/confirm non altera holdings (test FE mock API o e2e)
- [x] Regressione: nessuna route di esecuzione ordini
  - Verifica: grep routes: nessuna `trade` / `order` / `execute_trade`

---

## 16. Market intelligence per Advisor (insight only)

Obiettivo: news/headlines (e fundamentals opzionali) come contesto testuale per Advisor. Numeri restano da Analytics. Market non chiama LLM.

- [x] Protocollo `NewsFetcher` (ABC) in `src/pis/agents/market/` (o modulo dedicato) + fake adapter
  - Verifica: fake restituisce lista headlines di test
- [x] Persistenza headlines (tabella `news_items` o equivalente) + script/API fetch per ticker/portfolio
  - Verifica: mock fetcher → N row in DB; TestClient o agent method ok
- [x] Opzionale: fundamentals snapshot (PE, sector refresh) dietro interfaccia mockabile — solo storage/context, non “calcolo LLM”
  - Verifica: fake fundamentals → riga/campo persistito
- [x] Advisor: arricchire prompt context con news recenti + metrics Python; numeri nel prompt solo da Analytics
  - Verifica: mock LLM → assertion prompt contiene headline fixture e sharpe da metrics inject
- [x] Isolation: Market/Analytics restano senza LangChain/LLM
  - Verifica: test isolation import verdi (skill agent-isolation-check)

---

## 17. Product UI (React + TypeScript SPA)

Obiettivo: SPA Vite + React + TypeScript in `frontend/` allineata a `DESIGN.md`, consuma API FastAPI JSON. Numeri solo display da Analytics (nessun calcolo finanziario in TS). Nessuna CTA trade/order/esecuzione. Dashboard Jinja MVP (`src/pis/api/templates/dashboard.html`) da deprecare/sostituire.

Prerequisiti API: holdings/metrics/advise/journal/confirm già in MVP; portfolio entity §12, metrics history §13, reject/timeline §15, alerts §25, CSV import §26 sbloccano i task §17.7.

### 17.0 Scaffold React + TypeScript

- [x] Creare `frontend/` con Vite (`react-ts`), TypeScript strict, ESLint; script `dev` / `build` / `preview` / `test` (Vitest)
  - Verifica: `npm install` + `npm run build` + `npm test` (smoke) completano senza errori
- [x] Documentare in `README.md`: avvio FE (`npm run dev`), API (`uvicorn`), `VITE_API_BASE_URL`, header `X-API-Key` se `PIS_API_KEY` set — nessun secret in repo
  - Verifica: `.env.example` o nota README con placeholder Vite; `frontend/` senza chiavi reali
- [x] FastAPI: CORS per origin Vite (dev); in prod mount `frontend/dist` via `StaticFiles` + SPA fallback senza rompere `/health` e route API esistenti
  - Verifica: TestClient/options CORS ok; `GET /health` 200; route API JSON invariate; asset SPA serviti dopo build
- [x] Deprecare Jinja dashboard: `GET /dashboard` redirect all’SPA (o legacy documentato); migrare/rimuovere test HTML Jinja quando SPA copre il flusso
  - Verifica: redirect o nota README; test legacy aggiornati o rimossi; nessun nuovo template Jinja prodotto

### 17.1 Design system wiring (`DESIGN.md`)

- [x] Leggere `DESIGN.md`; mappare colors / typography / rounded / spacing / components → `frontend/src/styles/tokens.css` (CSS custom properties)
  - Verifica: token CSS presenti per primary, canvas light/dark, ink/mute, rounded, spacing; nessun colore inventato fuori system
- [x] Componenti base: `Button` (primary/dark/soft/outline), `TextInput`, `NavBar`, surface bands dark/light — solo pattern `DESIGN.md`
  - Verifica: smoke/render test dei tre componenti; tipografia Inter body + substitute display (Inter Display) documentato al posto di Aeonik Pro
- [x] Shell product (fintech app): nav dark + canvas bands; non marketing hero overload; dopo edit a `DESIGN.md` eseguire `npx @google/design.md lint DESIGN.md`
  - Verifica: layout shell usa token nav-bar / canvas; lint design ok se file toccato

### 17.2 API client tipizzato

- [x] Modulo `frontend/src/api/`: fetch wrapper + tipi allineati agli schemi Pydantic (holdings, metrics, advise, journal, decisions)
  - Verifica: unit test con `fetch` mock → path/method/body attesi; tipi compilano
- [x] Auth: invio `X-API-Key` da env Vite (`VITE_PIS_API_KEY`) o setting UI locale — mai hardcoded
  - Verifica: senza key su route protette → UI gestisce 401 senza crash; con key mock → 200

### 17.3 App shell e routing

- [x] React Router: `/` Overview, `/holdings`, `/metrics`, `/journal`, `/decisions`
  - Verifica: navigazione tra route senza full reload; link nav attivi
- [x] Shell condivisa: brand PIS, nav (`nav-bar` token), portfolio switcher globale (scope tutte le viste; id `default` finché §12 non espone CRUD portfolios)
  - Verifica: cambio portfolio aggiorna fetch holdings/metrics; layout desktop + mobile base

### 17.4 Viste (read path)

- [x] Vista Overview: summary holdings + ultimi metrics + CTA Advise (proposta only)
  - Verifica: test route/componente con client mock; dati da API; nessun bottone execute trade
- [x] Vista Holdings: tabella + form upsert (CRUD holdings HITL-safe)
  - Verifica: form presente; submit mock chiama API write; empty state se portfolio vuoto
- [x] Vista Metrics: sharpe, drawdown, exposures — **solo display** di JSON Analytics
  - Verifica: numeri renderizzati da fixture API; nessun ricalcolo Sharpe/drawdown in TS
- [x] Vista Journal: search + risultati (`GET /journal/search`)
  - Verifica: input query + lista risultati; empty state no hits
- [x] Vista Decisions: area proposta + Confirm (Reject quando API §15 esiste)
  - Verifica: markup azioni propose/confirm; grep `frontend/src` senza `execute_trade` / `place_order` / CTA “execute trade”
- [x] Empty states e copy coerenti con `DESIGN.md` su tutte le viste
  - Verifica: portfolio vuoto → empty state; nessun path UI di esecuzione ordini

### 17.5 HITL write path

- [x] Flusso Advise → mostra `AdvisorProposal` testuale; Confirm → `POST /decisions/confirm`; Reject → `POST /decisions/reject` quando §15 pronto
  - Verifica: test FE (mock API): dopo advise/confirm/reject quantity holdings invariate
- [x] Form outcome journal (`PATCH` outcome) quando API disponibile; copy UI “proposta / conferma / rifiuta” — mai “esegui ordine”
  - Verifica: submit outcome aggiorna UI da risposta API; holdings invariati

### 17.6 Charts (dopo API metrics history §13)

- [x] Chart equity / drawdown da `GET /analytics/metrics/{portfolio_id}/history` (o detail); lib leggera o SVG — solo plotting di serie Python
  - Verifica: fixture serie → chart render; assertion che TS non ricalcola metriche (solo format/plot)

### 17.7 Roadmap UI hooks (post-API) + Definition of Done

- [x] Portfolio entity switcher reale dopo CRUD §12 (lista da `GET /portfolios`)
  - Verifica: switcher elenca portfolio API; scope holdings/metrics per id selezionato
- [x] Panels metrics depth (rolling, correlazione, beta, HHI) dopo §13 — display only
  - Verifica: sezioni/panel presenti quando JSON API espone i campi; numeri da API
- [x] Display cash / benchmark / base_currency dopo §14
  - Verifica: patch portfolio riflettuto in UI metrics/overview
- [x] Decision timeline Accept/Reject/Outcome dopo §15
  - Verifica: timeline filtrabile; azioni HITL non mutano holdings
- [x] Alerts list read-only (rules/events) dopo §25 — notify, don’t trade
  - Verifica: lista eventi/regole; nessuna CTA auto-rebalance/trade
- [x] Import CSV: upload + preview dry-run + conferma apply esplicita dopo §26
  - Verifica: dry-run non applica; apply solo su confirm utente
- [x] DoD FE: `npm run build` + `npm test` verdi; `docs/architecture.md` aggiornato (UI = React SPA `frontend/`, non Jinja); README quick start FE; Jinja rimossa o redirect-only; regressione no-trade (grep FE + API)
  - Verifica: checklist sopra soddisfatta; nessun path trade automatico in docs/UI

---

## 24. Documentazione di sistema

Obiettivo: documentazione chiara e navigabile — struttura del repo, cosa fa il sistema, filosofia/approccio, flusso HITL, schema/API/agent, e **dove modificare ogni parametro configurabile**. Nessun path di trade automatico.  
Questa sezione fonda l’**obbligo documentazione §24+**: dopo il DoD qui sotto, ogni task delle sezioni successive deve aggiornare i docs rilevanti (vedi intro `TODO.md`).

- [x] Creare `docs/README.md` come hub: elenco file con 1 frase ciascuno + ordine di lettura (nuovo contributor → operatore → estensione codice)
  - Verifica: hub linka tutti i file in `docs/` + `README.md` / `README_SETUP.md` / `DESIGN.md` / `AGENTS.md`; nessun orphan
- [x] Espandere `docs/architecture.md`: filosofia (4 punti), stack, package layout `src/pis/` (mappa cartelle → responsabilità), data flow Market→Analytics→Advisor→HITL→Journal, tabella agent Must/Must-not, API flow aggiornato (portfolios, metrics history, decisions accept/reject/outcome, FX/benchmark), nota UI (Jinja legacy vs React §17)
  - Verifica: sezioni presenti; grep `docs/` senza `execute_trade` / auto-trade come feature; flussi §12–15 descritti
- [x] Allineare `docs/schema.md` ai modelli in `src/pis/models/` + ultime migrazioni Alembic (tabelle, enum, FK, campi metrics estesi)
  - Verifica: ogni tabella modello ha sezione; colonne chiave (cash, FX, benchmark, decision status, extended metrics) documentate
- [x] Creare `docs/configuration.md` (single source of truth dei knobs): env / `.env.example` ↔ `Settings` in `src/pis/config.py`; dove si caricano (`get_settings()`, deps API); parametri analytics non in env (`DEFAULT_ROLLING_WINDOW`, `periods_per_year`, `risk_free_rate` + path in `metrics.py` / `AnalyticsAgent`); fetch CLI/compose `FETCH_*`; come cambiare LLM/embeddings (`stub`/`fake` vs `openai`) senza toccare la math
  - Verifica: tabella env completa vs `.env.example`; sezione “parametri codice” con path file; nota “mai hardcodare secret”
- [x] Creare `docs/agents.md`: per Market / Analytics / Advisor / Journal — input/output, protocolli (`PriceFetcher`, `FxFetcher`, `EmbeddingProvider`), dove iniettare fake nei test, isolation no-LLM, HITL
  - Verifica: 4 sezioni agent; protocolli e path citati; nota HITL Advisor/Journal senza mutate holdings
- [x] Creare `docs/api.md`: method/path, auth (`X-API-Key` quando `PIS_API_KEY` set), effetto su DB (advise/confirm/reject non mutano holdings). Allineato a `src/pis/api/routes_*.py`
  - Verifica: ogni router pubblico ha riga; `/health` pubblico; nessuna route trade/order
- [x] Aggiornare `README.md`: link hub `docs/README.md`, sezione Documentazione con mappa breve, rimando a `docs/configuration.md` per parametri; quick start coerente con architecture (nota SPA §17 se Jinja ancora legacy)
  - Verifica: da solo README si arriva a architettura, schema, config, API; quick start non contraddice `docs/architecture.md`
- [x] Creare `docs/contributing.md`: Schema→Code→Test→Integration, comandi canonici (`pip install -e ".[dev]"`, `docker compose up -d`, `pytest`, `verify_gate.sh`), checklist “prima modifica” (leggere architecture/schema; da §24+ aggiornare docs), rimando `AGENTS.md` / skills
  - Verifica: checklist presente con link ai file; comandi copy-paste; obbligo docs §24+ citato
- [x] DoD §24: hub + architecture + schema + configuration + agents + api + contributing + README aggiornato; un nuovo developer senza codice capisce cosa fa, come è strutturato, l’approccio, dove cambiare parametri
  - Verifica: item 1–8 sopra `- [x]`; `docs/` senza trade automatico come feature

---

## 25. Alert & automation (notify, don’t trade)

Obiettivo: soglie e job periodici che notificano; mai eseguire ordini.  
**Docs obbligatori:** ogni task aggiorna `docs/schema.md` / `docs/api.md` / `docs/architecture.md` / `docs/configuration.md` / `README.md` dove pertinente (e `.env.example` se nuovi knobs).

- [x] Modello `AlertRule` + `AlertEvent` (portfolio_id, metrica, operatore, soglia, active) + aggiornare `docs/schema.md`
  - Verifica: CRUD round-trip regole; insert event; schema doc descrive tabelle/colonne
- [x] Valutatore pure-Python in Analytics o servizio dedicato: drawdown, peso settore max, cash min + nota in `docs/agents.md` / architecture
  - Verifica: snapshot sotto/sopra soglia → event creato / non creato come atteso; docs descrivono regole valute (notify, don’t trade)
- [x] API: `GET/POST /alerts/rules`, `GET /alerts/events` (portfolio-scoped) + aggiornare `docs/api.md`
  - Verifica: TestClient create rule → evaluate → event listabile; catalogo API allineato
- [x] Job/script schedulato: `compute_and_persist` + evaluate alerts (`scripts/` o compose profile) + documentare in `README.md` / `docs/configuration.md`
  - Verifica: dry-run/test exit 0; docs con comandi; nessun side-effect su holdings
- [x] Notifier opzionale (webhook/email) dietro protocollo; default stub/log + knobs in `docs/configuration.md` / `.env.example` se introdotti
  - Verifica: fake notifier chiamato su breach; senza config → solo persist event; docs/env allineati
- [x] Documentare in docs + README: alert ≠ trade; nessun auto-rebalance
  - Verifica: nota esplicita in `docs/architecture.md` o `README.md`
- [x] UI alerts read-only: vedi §17.7 (React SPA) + nota UI in `docs/architecture.md` se cambia superficie
  - Verifica: lista rules/events in SPA; nessuna CTA trade/auto-rebalance; docs UI coerenti

---

## 26. Import / export

Obiettivo: CSV holdings con dry-run HITL; export dati. Apply muta holdings solo su conferma esplicita utente.  
**Docs obbligatori:** aggiornare `docs/api.md`, `docs/architecture.md` (flusso dry-run→confirm), `README.md` dove serve.

- [x] Parser CSV holdings (ticker, quantity, avg_cost, opz. portfolio) in `src/pis/` (servizio dedicato) + nota formato in docs/README
  - Verifica: CSV fixture → row parse ok; riga invalida → errore per-riga; formato colonne documentato
- [x] Endpoint `POST /holdings/import` con `dry_run=true|false`: dry-run report; apply upsert solo se false + auth + `docs/api.md`
  - Verifica: dry-run non scrive DB; apply crea/aggiorna holdings; report errori; API doc allineata (HITL)
- [x] Export: `GET` CSV/JSON holdings, metrics history, journal entries (portfolio-scoped) + `docs/api.md`
  - Verifica: TestClient export → contenuto atteso; portfolio B non include A; export documentato
- [x] UI import CSV (upload + dry-run preview + confirm apply): vedi §17.7 (React SPA) + docs architecture se serve
  - Verifica: UI presente; apply richiede azione esplicita; dry-run non muta DB; docs coerenti

---

## 27. Universo asset esteso

Obiettivo: tipi oltre ETF/STOCK. Niente options/derivatives in questo tranche.  
**Docs obbligatori:** `docs/schema.md`, `docs/agents.md` (limiti fetcher), README limiti prodotto, `docs/user-guide.md` (tipi asset in holdings/metrics; limiti prodotto).

- [x] Estendere `AssetType` in `src/pis/models/enums.py`: `BOND`, `CRYPTO` (+ `CASH` se non già in §14) + `docs/schema.md`
  - Verifica: test enum serializzazione; migrazione DB se tipo DB-enum; enum documentato in schema
- [x] MarketAgent.upsert_asset accetta nuovi tipi; fetch prezzi via adapter; documentare limiti yfinance in `docs/agents.md` + nota tipi BOND/CRYPTO in `docs/user-guide.md`
  - Verifica: upsert BOND/CRYPTO; mock fetch → OHLCV store; limiti adapter in docs; user-guide menziona i nuovi tipi
- [x] Analytics exposures raggruppano per nuovi tipi/settori senza rompere ETF/STOCK + nota in `docs/agents.md` / architecture + `docs/user-guide.md` (metrics/exposures)
  - Verifica: portfolio misto → exposures_json chiavi tipo coerenti; docs sistema e user-guide aggiornate
- [x] Documentare in `docs/schema.md` / README / `docs/user-guide.md`: no options, futures, derivatives in questo tranche
  - Verifica: nota limiti presente e coerente con enum (schema, README, user-guide)

---

## 28. Auth multi-utente & ownership

Obiettivo: isolation per utente oltre API-key condivisa. `/health` resta pubblico.  
**Docs obbligatori:** `docs/schema.md`, `docs/api.md`, `docs/configuration.md`, `docs/user-guide.md` (auth pratica, isolation), `.env.example` se nuovi knobs.

- [x] Modello `User` (+ API key o credential hash) e ownership `portfolios.owner_user_id` (o tabella link) + `docs/schema.md` + nota ownership in `docs/user-guide.md`
  - Verifica: create user + portfolio owned; CRUD round-trip; schema doc users/ownership; user-guide spiega isolation
- [x] Middleware/deps: risolvere utente da header/key; scope query portfolio/holdings all’owner + `docs/api.md` / configuration + `docs/user-guide.md`
  - Verifica: user A non lista holdings/portfolio di B → 404/403; A vede i propri; auth flow documentato in api + user-guide
- [x] Proteggere write/advise/confirm/import; `/health` e eventuali static pubblici senza auth utente + `docs/api.md` + `docs/user-guide.md`
  - Verifica: senza credenziali → 401 sulle protette; health 200; matrice auth in docs; user-guide dice cosa richiede chiave
- [x] Audit log: record su advise, confirm/reject, mutate holdings (chi, cosa, when) + `docs/schema.md` + nota breve in `docs/user-guide.md` se visibile all’utente
  - Verifica: dopo advise+confirm, ≥2 audit row con user_id e action; audit documentato
- [x] Migrazione + doc `docs/schema.md` users/ownership/audit + allineare `docs/user-guide.md` se cambia il modello utente
  - Verifica: schema e `alembic upgrade head` ok su DB test; docs sistema e user-guide allineati
- [x] Retrocompat: mode single-tenant (API-key globale) ancora supportato via settings + `docs/configuration.md` / `.env.example` + `docs/user-guide.md`
  - Verifica: con multi-user off, test API esistenti restano verdi; toggle documentato in configuration e user-guide

---

## 29. Broker sync read-only (HITL)

Obiettivo: leggere posizioni da broker e proporre sync; applicare solo dopo confirm utente. **Mai** place order.  
**Docs obbligatori:** `docs/agents.md`, `docs/api.md`, `docs/configuration.md`, `README.md`, `docs/user-guide.md` (preview → confirm; no place order), `.env.example` (placeholder credenziali).

- [x] Protocollo `BrokerPositionReader` in `src/pis/agents/market/` (o `brokers/`): lista posizioni normalizzate + `docs/agents.md` + cenni in `docs/user-guide.md`
  - Verifica: fake broker → posizioni fixture; protocollo documentato; nessun metodo place_order in docs/API/user-guide
- [x] Servizio diff: broker positions vs holdings DB → proposed upserts/deletes (report) + nota HITL in architecture + flusso preview in `docs/user-guide.md`
  - Verifica: mismatch fixture → diff con add/update attesi; nessun write finché non confirm; flusso preview documentato (architecture + user-guide)
- [x] Endpoint `POST /brokers/sync/preview` e `POST /brokers/sync/confirm` (confirm applica upsert holdings) + `docs/api.md` + `docs/user-guide.md`
  - Verifica: preview no DB mutate; confirm aggiorna holdings; nessun endpoint place_order; API doc e user-guide allineati
- [x] Enforce: adapter non espone metodi di trading; grep/test isolation “no order” + nota in `docs/agents.md` + `docs/user-guide.md`
  - Verifica: API pubblica reader senza `place_order` / `execute`; test o assertion dir(); docs isolation (agents + user-guide)
- [x] Documentare HITL sync in README e `docs/user-guide.md`; credenziali broker solo via `.env` / settings + `docs/configuration.md`
  - Verifica: `.env.example` placeholder senza secret; README + user-guide flusso preview → confirm; configuration allineata

---

## 30. Production readiness

Obiettivo: operabilità oltre laptop; DoD prodotto senza tradire HITL.  
**Docs obbligatori:** `README.md` / `README_SETUP.md`, `docs/deploy.md` (o sezione equivalente), `docs/architecture.md`, `docs/user-guide.md` (rate limit, ops utente/operatore), checklist filosofia.

- [x] Rate limiting su write/advise (middleware o dependency); health escluso + nota in `docs/api.md` / configuration + `docs/user-guide.md` (429)
  - Verifica: N+1 richieste rapide → 429 su route protetta; health ok; limiti documentati in api e user-guide
- [x] Documentare backup/restore volume Postgres + `alembic` in `README.md` o `README_SETUP.md` + cenni operativi in `docs/user-guide.md`
  - Verifica: sezione backup presente con comandi copy-paste; user-guide linka o riassume per operatore
- [x] Checklist deploy (compose prod / reverse proxy / env): file `docs/deploy.md` o sezione README + link da `docs/README.md` + nota in `docs/user-guide.md`
  - Verifica: checklist elenca DB, migrations, `PIS_API_KEY`, provider LLM/embeddings, no trade; hub docs e user-guide aggiornati
- [x] Aggiornare README e `docs/user-guide.md` flusso e2e prodotto (portfolio entity → analytics depth → advise → accept/reject → outcome → alerts)
  - Verifica: quick start e user-guide riflettono endpoint nuovi senza citare esecuzione ordini come feature; docs API coerenti
- [x] Definition of Done prodotto: `pytest -q` + `pytest -m integration` verdi con fake/stub; CI verde + nota in `docs/contributing.md` + conferma DoD in `docs/user-guide.md` (prodotto usabile)
  - Verifica: suite locale/CI passa senza `OPENAI_API_KEY`; DoD documentato
- [x] Revisione finale filosofia: Python=Math, LLM=Insight, HITL, Memory First — checklist in docs + disclaimer HITL in `docs/user-guide.md`
  - Verifica: `docs/architecture.md` aggiornato con flussi 12–29 rilevanti; user-guide senza path trade automatico; nessun path trade automatico

---

## 31. Documentazione end-user

Obiettivo: guida navigabile in inglese per chi usa la SPA / il flusso HITL, non per chi modifica il codice. Path canonico: `docs/user-guide.md`. Proposals only — nessun path di trade automatico.  
Se un item §27–§30 è stato implementato prima di questa sezione, la guida deve già includere quelle superfici; qui si completa e chiude il DoD end-user.

- [x] Creare `docs/user-guide.md` con: cos’è il prodotto, filosofia HITL in linguaggio non-tecnico, disclaimer “proposals only / no automatic trades”
  - Verifica: file presente; sezioni intro + HITL + disclaimer; nessun path trade automatico
- [x] Sezioni per pagina SPA attuale: Overview, Holdings (CRUD + CSV dry-run→confirm), Metrics (numeri da Analytics), Journal, Decisions (advise → accept/reject → outcome), Alerts (notify, don’t trade)
  - Verifica: ogni route SPA ha una sezione; Holdings documenta dry-run vs apply; Alerts senza CTA trade
- [x] Flusso end-to-end utente: fetch/metrics → advise → accept/reject → outcome; cash/benchmark/base currency dove già in UI
  - Verifica: walkthrough e2e presente; coerenza con README quick start senza contraddizioni HITL
- [x] Auth pratica: quando serve `X-API-Key` / impostazione FE; `/health` pubblico
  - Verifica: sezione auth spiega chiave FE e health pubblico; nessun secret reale
- [x] Limiti prodotto attuali (tipi asset, no trade, stub LLM) + link a docs di sistema per operatori
  - Verifica: limiti espliciti; link a `docs/README.md` / configuration / architecture
- [x] Collegare la guida da `docs/README.md` (catalog + reading order “End user”) e da `README.md` (link breve)
  - Verifica: hub e README linkano `docs/user-guide.md`; nessun orphan
- [x] DoD §31: un utente senza codice capisce come usare la SPA e il flusso HITL; nessun path trade automatico nella guida
  - Verifica: item 1–6 sopra `- [x]`; grep guida senza `execute_trade` / auto-trade come feature

---

## 32. Security & quality hardening

Obiettivo: chiudere gap di authz multi-utente e hardening ops emersi da audit/code review; nessun path di trade automatico. CRUD holdings diretti restano edit manuale documentato (non rewrite HITL).  
**Docs obbligatori:** ogni task aggiorna `docs/api.md`, `docs/configuration.md`, `docs/deploy.md`, `docs/architecture.md`, `docs/user-guide.md` dove cambia auth/superficie (e `.env.example` se nuovi knobs).

### 32.1 Authz & multi-user isolation

- [x] CSV import: ownership check (`require_portfolio` o equivalente) per **ogni** `portfolio_id` di riga, non solo il default query — `src/pis/services/holdings_import.py` + `routes_portfolio.py`
  - Verifica: test multi-user A apply CSV con row su portfolio di B → error/skip e nessun write; docs api allineati
- [x] Journal create/patch: `require_portfolio` / ownership su `portfolio_id` in create e su entry→portfolio in patch outcome — `routes_journal.py`
  - Verifica: user A non crea/patch entry di B → 404/403; docs api + user-guide auth
- [x] Journal search: `require_api_key` quando `PIS_API_KEY` set; filtrare per portfolio owned (+ opz. `portfolio_id`) — `routes_journal.py` + `JournalAgent.search_similar`
  - Verifica: senza key → 401 se gate on; search non restituisce row di altri owner; docs api
- [x] Decisions list: in multi-user richiedere `portfolio_id` o limitare ai portfolio owned — `routes_decisions.py`
  - Verifica: list senza scope non espone tutti i journal; test isolation A/B; docs api
- [x] Sensitive GETs (holdings, export, metrics, journal, alerts) dietro `require_api_key` quando `PIS_API_KEY` set; `/health` e static SPA restano pubblici — `deps.py` + `routes_*`
  - Verifica: matrice test GET protetto senza key → 401; `/health` 200; docs api + user-guide
- [x] Fail-closed prod: rifiutare metodi mutanti (o refuse start) se `PIS_API_KEY` vuoto salvo flag esplicito open-API; knobs in `config.py` / `.env.example` + `docs/deploy.md` / configuration
  - Verifica: setting documentato; path test/dev con flag o key vuota ancora verde; docs allineati

### 32.2 API surface hardening

- [x] Metrics recompute: spostare da GET unauthenticated — `POST .../compute` **oppure** gate `compute=true` con `require_api_key` — `routes_analytics.py`
  - Verifica: senza key, compute non persiste snapshot; docs api
- [x] Map errori dominio Analytics (`MissingFxRateError`, `EmptySeriesError`, …) → HTTP 422 su routes metrics/compute — `routes_analytics.py`
  - Verifica: FX assente / serie vuota → 422 non 500; docs api se status documentati
- [x] Security headers middleware: CSP, `X-Content-Type-Options`, `Referrer-Policy`, `X-Frame-Options` / `frame-ancestors` — `main.py`
  - Verifica: headers presenti su `/health` o `/app`; nota in `docs/deploy.md`
- [x] CORS: allowlist esplicita di methods/headers (origins da settings invariati) — `main.py`
  - Verifica: OPTIONS Vite ok; nessun `allow_methods=["*"]` / `allow_headers=["*"]`; docs configuration
- [x] `.gitignore`: aggiungere `*.pem`, `*.key`, `credentials.json`, `frontend/.env`
  - Verifica: pattern presenti; `.env` ancora ignorato
- [x] Rate-limit bucket id = hash della API key (non plaintext) — `rate_limit.py`
  - Verifica: unit test bucket = digest; comportamento 429 invariato; nota security in docs se serve
- [x] Sanitize `Content-Disposition` filename export (charset sicuro su `portfolio_id`) — `routes_export.py`
  - Verifica: id con caratteri strani → filename safe; test export
- [x] SMTP notifier: fail closed se STARTTLS fallisce (salvo flag insecure esplicito) — `notifier.py` + config/docs
  - Verifica: mock STARTTLS fail → nessun send cleartext; knob in `.env.example` / configuration
- [x] Webhook URL allowlist: solo `https` + block private/link-local — `notifier.py`
  - Verifica: http / IP privato rifiutati; docs configuration
- [x] Disabilitare o proteggere OpenAPI `/docs` e `/redoc` in profilo production — `main.py` + settings
  - Verifica: prod setting → docs 404 o auth; documentato in deploy/configuration

### 32.3 Correctness & quality

- [x] Harden Advisor JSON parse (JSON mode / strip fence + `ValidationError` → 422/502) — `advisor/agent.py`
  - Verifica: testo LLM malformato → status controllato non 500; docs agents se comportamento cambia
- [x] Post-validate Advisor `metric_references` contro metriche Analytics in context — schema + agent
  - Verifica: numeri inventati droppati o flaggati; test; nota filosofia in docs/agents
- [x] `search_similar(..., portfolio_id=)` per API journal e context Advisor — journal agent + `advisor/context.py`
  - Verifica: prompt Advisor solo decisioni stesso portfolio; test isolation
- [x] Batch load `MarketPrice` in Analytics (`asset_id IN (...)`) — `analytics/agent.py`
  - Verifica: una query per N holdings; golden metrics invariati
- [x] Pagination / `limit` default su decisions list, metrics history, alert events
  - Verifica: cap di default; overflow richiede offset/page; docs api
- [x] Confirm/reject holdings fingerprint scoped al `portfolio_id` (come AlertEvaluator) — `routes_decisions.py`
  - Verifica: fingerprint non scans all holdings; test HITL invariato
- [x] Guard zero market-value prima di dividere per `weights.sum()` — `analytics/agent.py`
  - Verifica: MV zero → errore tipizzato / 422, non `ZeroDivisionError`
- [x] `broker_provider` non supportato → errore esplicito 4xx (non fake vuoto silenzioso) — `routes_brokers.py`
  - Verifica: provider sconosciuto → 4xx + messaggio; docs api / agents / user-guide
