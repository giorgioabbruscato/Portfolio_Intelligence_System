# Portfolio Intelligence System — MVP + Product Roadmap

Ordine: Schema → Code → Test → Integration.  
Filosofia: Python = Math, LLM = Insight, Human-in-the-Loop, Memory First.  
Stack backend: Python 3.11, FastAPI, Pandas, SQLAlchemy, LangChain, PostgreSQL + TimescaleDB + PGVector.  
Stack UI: React + TypeScript (Vite SPA in `frontend/`), design system `DESIGN.md` — non Jinja. FE display-only su numeri da Analytics; nessun trade/esecuzione.

Sezioni **0–11**: MVP + usabilità + multi-portfolio + hardening (completate; dashboard Jinja MVP legacy da deprecare in §17).  
Sezioni **12+**: product backlog verso un PIS completo. Nessun task di esecuzione ordini/trade automatici; Advisor e decisioni restano proposta/memoria only. UI prodotto in §17.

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
- [ ] Migrazione Alembic: crea `portfolios`, seed riga `default`, allinea `holdings.portfolio_id` / `metrics_snapshot.portfolio_id` (FK o vincolo documentato)
  - Verifica: `alembic upgrade head` su DB di test; holdings legacy restano sotto portfolio `default`
- [ ] Schemi Pydantic + CRUD API in `src/pis/api/`: `GET/POST /portfolios`, `GET/PATCH/DELETE /portfolios/{id}`
  - Verifica: TestClient create → list → patch → delete; delete portfolio con holdings → 4xx o cascade documentato
- [ ] Wire metrics/advise/holdings al portfolio esistente (404 se id assente)
  - Verifica: metrics/advise su portfolio inesistente → 404; su `default` invariati
- [ ] UI portfolio switcher reale: vedi §17.3 / §17.7 (React; dipende da CRUD `/portfolios` sopra)
  - Verifica: dopo API portfolios, switcher SPA elenca portfolio e filtra holdings/metrics

---

## 13. Analytics & risk depth (Python only)

Obiettivo: metriche ricche calcolate solo in Analytics (Pandas/NumPy). Nessun LLM. Isolamento: skill `.cursor/skills/agent-isolation-check/`.

- [ ] Funzioni pure in `src/pis/agents/analytics/`: equity curve / cumulative returns da prezzi + holdings
  - Verifica: fixture prezzi noti → serie equity golden (tolleranza float)
- [ ] Rolling Sharpe e rolling volatility (finestra configurabile)
  - Verifica: serie sintetica → valori attesi; serie troppo corta → errore tipizzato o risultato documentato
- [ ] Matrice di correlazione tra holdings (returns)
  - Verifica: due asset sintetici correlati → coefficiente ≈ atteso
- [ ] Beta vs benchmark ticker (returns portfolio vs benchmark)
  - Verifica: fixture → beta golden; benchmark assente → errore/422 documentato
- [ ] Concentration (HHI) e contribution to return/risk per asset
  - Verifica: portfolio fixture → HHI e contributi coerenti con pesi
- [ ] Persistere metriche estese: estendere `metrics_snapshot` e/o tabella collegata Timescale; `AnalyticsAgent.compute_and_persist` le scrive
  - Verifica: dopo run, ultimo snapshot (o row collegata) contiene campi nuovi non null dove applicabile
- [ ] Endpoint `GET /analytics/metrics/{portfolio_id}/history` (range temporale) + eventuale detail correlazione/beta
  - Verifica: TestClient → JSON con serie/snapshot; numeri da DB/Analytics non da LLM
- [ ] Regressione: AnalyticsAgent non importa / non chiama LLM
  - Verifica: test isolation import verde

---

## 14. Benchmark, cash e multi-currency

Obiettivo: cash sul portfolio, FX verso `base_currency`, benchmark configurabile. Market/Analytics solo Python; nessun trade.

- [ ] Supporto cash: campo `cash_balance` su `portfolios` e/o `AssetType.CASH`; exposures includono cash
  - Verifica: portfolio con cash + holdings → pesi sommano a ~1; cash in `exposures_json`
- [ ] Modello/fetch FX: tassi (es. tabella o serie) + conversione prezzi/holdings a `base_currency` in Analytics
  - Verifica: holding in valuta diversa → valore convertito golden; FX mancante → errore tipizzato
- [ ] Campo `benchmark_ticker` (o FK asset) su `portfolios`; MarketAgent può fetchare il benchmark
  - Verifica: set benchmark → fetch store OHLCV; metrics usano quel ticker
- [ ] Metriche vs benchmark in Analytics: excess return, tracking error (Python)
  - Verifica: fixture portfolio+benchmark → excess/TE attesi
- [ ] API: patch portfolio per cash/benchmark/base_currency; metrics response include campi relativi
  - Verifica: TestClient patch → get metrics riflette benchmark/cash
- [ ] Documentare in `docs/schema.md` cash + FX + benchmark
  - Verifica: nota schema allineata ai modelli
- [ ] UI display cash / benchmark / base_currency: vedi §17.7 (React SPA)
  - Verifica: overview/metrics SPA mostrano campi da API portfolio/metrics

---

## 15. Decision lifecycle (HITL completo)

Obiettivo: ciclo advise → accept/reject → outcome senza mutare holdings. Nessun `/trade` / `execute_trade`.

- [ ] Schema stati decisione: `proposed` | `accepted` | `rejected` | `outcome_recorded` (enum + doc in `docs/schema.md`)
  - Verifica: serializzazione enum; valori invalidi rifiutati
- [ ] Collegare proposta Advisor a `journal_entries` (campo `status`, opz. `proposal_json` / ref metrics)
  - Verifica: dopo advise+persist (o confirm path), entry ha status `proposed` o equivalente documentato
- [ ] Endpoint `POST /decisions/reject` → journal status `rejected`; **non** muta holdings
  - Verifica: TestClient reject → entry rejected; quantity holdings invariate
- [ ] Estendere confirm: status `accepted`; outcome successivo → `outcome_recorded` via PATCH outcome esistente
  - Verifica: accept → outcome patch → status finale; holdings invariati
- [ ] Endpoint `GET /decisions` o `/journal/timeline` (filtro portfolio, status, range date)
  - Verifica: TestClient lista ordinata; filtri status funzionano
- [ ] UI Accept / Reject / outcome / timeline: vedi §17.5 / §17.7 (React SPA)
  - Verifica: azioni SPA presenti; reject/confirm non altera holdings (test FE mock API o e2e)
- [ ] Regressione: nessuna route di esecuzione ordini
  - Verifica: grep routes: nessuna `trade` / `order` / `execute_trade`

---

## 16. Market intelligence per Advisor (insight only)

Obiettivo: news/headlines (e fundamentals opzionali) come contesto testuale per Advisor. Numeri restano da Analytics. Market non chiama LLM.

- [ ] Protocollo `NewsFetcher` (ABC) in `src/pis/agents/market/` (o modulo dedicato) + fake adapter
  - Verifica: fake restituisce lista headlines di test
- [ ] Persistenza headlines (tabella `news_items` o equivalente) + script/API fetch per ticker/portfolio
  - Verifica: mock fetcher → N row in DB; TestClient o agent method ok
- [ ] Opzionale: fundamentals snapshot (PE, sector refresh) dietro interfaccia mockabile — solo storage/context, non “calcolo LLM”
  - Verifica: fake fundamentals → riga/campo persistito
- [ ] Advisor: arricchire prompt context con news recenti + metrics Python; numeri nel prompt solo da Analytics
  - Verifica: mock LLM → assertion prompt contiene headline fixture e sharpe da metrics inject
- [ ] Isolation: Market/Analytics restano senza LangChain/LLM
  - Verifica: test isolation import verdi (skill agent-isolation-check)

---

## 17. Product UI (React + TypeScript SPA)

Obiettivo: SPA Vite + React + TypeScript in `frontend/` allineata a `DESIGN.md`, consuma API FastAPI JSON. Numeri solo display da Analytics (nessun calcolo finanziario in TS). Nessuna CTA trade/order/esecuzione. Dashboard Jinja MVP (`src/pis/api/templates/dashboard.html`) da deprecare/sostituire.

Prerequisiti API: holdings/metrics/advise/journal/confirm già in MVP; portfolio entity §12, metrics history §13, reject/timeline §15, alerts §18, CSV import §19 sbloccano i task §17.7.

### 17.0 Scaffold React + TypeScript

- [ ] Creare `frontend/` con Vite (`react-ts`), TypeScript strict, ESLint; script `dev` / `build` / `preview` / `test` (Vitest)
  - Verifica: `npm install` + `npm run build` + `npm test` (smoke) completano senza errori
- [ ] Documentare in `README.md`: avvio FE (`npm run dev`), API (`uvicorn`), `VITE_API_BASE_URL`, header `X-API-Key` se `PIS_API_KEY` set — nessun secret in repo
  - Verifica: `.env.example` o nota README con placeholder Vite; `frontend/` senza chiavi reali
- [ ] FastAPI: CORS per origin Vite (dev); in prod mount `frontend/dist` via `StaticFiles` + SPA fallback senza rompere `/health` e route API esistenti
  - Verifica: TestClient/options CORS ok; `GET /health` 200; route API JSON invariate; asset SPA serviti dopo build
- [ ] Deprecare Jinja dashboard: `GET /dashboard` redirect all’SPA (o legacy documentato); migrare/rimuovere test HTML Jinja quando SPA copre il flusso
  - Verifica: redirect o nota README; test legacy aggiornati o rimossi; nessun nuovo template Jinja prodotto

### 17.1 Design system wiring (`DESIGN.md`)

- [ ] Leggere `DESIGN.md`; mappare colors / typography / rounded / spacing / components → `frontend/src/styles/tokens.css` (CSS custom properties)
  - Verifica: token CSS presenti per primary, canvas light/dark, ink/mute, rounded, spacing; nessun colore inventato fuori system
- [ ] Componenti base: `Button` (primary/dark/soft/outline), `TextInput`, `NavBar`, surface bands dark/light — solo pattern `DESIGN.md`
  - Verifica: smoke/render test dei tre componenti; tipografia Inter body + substitute display (Inter Display) documentato al posto di Aeonik Pro
- [ ] Shell product (fintech app): nav dark + canvas bands; non marketing hero overload; dopo edit a `DESIGN.md` eseguire `npx @google/design.md lint DESIGN.md`
  - Verifica: layout shell usa token nav-bar / canvas; lint design ok se file toccato

### 17.2 API client tipizzato

- [ ] Modulo `frontend/src/api/`: fetch wrapper + tipi allineati agli schemi Pydantic (holdings, metrics, advise, journal, decisions)
  - Verifica: unit test con `fetch` mock → path/method/body attesi; tipi compilano
- [ ] Auth: invio `X-API-Key` da env Vite (`VITE_PIS_API_KEY`) o setting UI locale — mai hardcoded
  - Verifica: senza key su route protette → UI gestisce 401 senza crash; con key mock → 200

### 17.3 App shell e routing

- [ ] React Router: `/` Overview, `/holdings`, `/metrics`, `/journal`, `/decisions`
  - Verifica: navigazione tra route senza full reload; link nav attivi
- [ ] Shell condivisa: brand PIS, nav (`nav-bar` token), portfolio switcher globale (scope tutte le viste; id `default` finché §12 non espone CRUD portfolios)
  - Verifica: cambio portfolio aggiorna fetch holdings/metrics; layout desktop + mobile base

### 17.4 Viste (read path)

- [ ] Vista Overview: summary holdings + ultimi metrics + CTA Advise (proposta only)
  - Verifica: test route/componente con client mock; dati da API; nessun bottone execute trade
- [ ] Vista Holdings: tabella + form upsert (CRUD holdings HITL-safe)
  - Verifica: form presente; submit mock chiama API write; empty state se portfolio vuoto
- [ ] Vista Metrics: sharpe, drawdown, exposures — **solo display** di JSON Analytics
  - Verifica: numeri renderizzati da fixture API; nessun ricalcolo Sharpe/drawdown in TS
- [ ] Vista Journal: search + risultati (`GET /journal/search`)
  - Verifica: input query + lista risultati; empty state no hits
- [ ] Vista Decisions: area proposta + Confirm (Reject quando API §15 esiste)
  - Verifica: markup azioni propose/confirm; grep `frontend/src` senza `execute_trade` / `place_order` / CTA “execute trade”
- [ ] Empty states e copy coerenti con `DESIGN.md` su tutte le viste
  - Verifica: portfolio vuoto → empty state; nessun path UI di esecuzione ordini

### 17.5 HITL write path

- [ ] Flusso Advise → mostra `AdvisorProposal` testuale; Confirm → `POST /decisions/confirm`; Reject → `POST /decisions/reject` quando §15 pronto
  - Verifica: test FE (mock API): dopo advise/confirm/reject quantity holdings invariate
- [ ] Form outcome journal (`PATCH` outcome) quando API disponibile; copy UI “proposta / conferma / rifiuta” — mai “esegui ordine”
  - Verifica: submit outcome aggiorna UI da risposta API; holdings invariati

### 17.6 Charts (dopo API metrics history §13)

- [ ] Chart equity / drawdown da `GET /analytics/metrics/{portfolio_id}/history` (o detail); lib leggera o SVG — solo plotting di serie Python
  - Verifica: fixture serie → chart render; assertion che TS non ricalcola metriche (solo format/plot)

### 17.7 Roadmap UI hooks (post-API) + Definition of Done

- [ ] Portfolio entity switcher reale dopo CRUD §12 (lista da `GET /portfolios`)
  - Verifica: switcher elenca portfolio API; scope holdings/metrics per id selezionato
- [ ] Panels metrics depth (rolling, correlazione, beta, HHI) dopo §13 — display only
  - Verifica: sezioni/panel presenti quando JSON API espone i campi; numeri da API
- [ ] Display cash / benchmark / base_currency dopo §14
  - Verifica: patch portfolio riflettuto in UI metrics/overview
- [ ] Decision timeline Accept/Reject/Outcome dopo §15
  - Verifica: timeline filtrabile; azioni HITL non mutano holdings
- [ ] Alerts list read-only (rules/events) dopo §18 — notify, don’t trade
  - Verifica: lista eventi/regole; nessuna CTA auto-rebalance/trade
- [ ] Import CSV: upload + preview dry-run + conferma apply esplicita dopo §19
  - Verifica: dry-run non applica; apply solo su confirm utente
- [ ] DoD FE: `npm run build` + `npm test` verdi; `docs/architecture.md` aggiornato (UI = React SPA `frontend/`, non Jinja); README quick start FE; Jinja rimossa o redirect-only; regressione no-trade (grep FE + API)
  - Verifica: checklist sopra soddisfatta; nessun path trade automatico in docs/UI

---

## 18. Alert & automation (notify, don’t trade)

Obiettivo: soglie e job periodici che notificano; mai eseguire ordini.

- [ ] Modello `AlertRule` + `AlertEvent` (portfolio_id, metrica, operatore, soglia, active)
  - Verifica: CRUD round-trip regole; insert event
- [ ] Valutatore pure-Python in Analytics o servizio dedicato: drawdown, peso settore max, cash min
  - Verifica: snapshot sotto/sopra soglia → event creato / non creato come atteso
- [ ] API: `GET/POST /alerts/rules`, `GET /alerts/events` (portfolio-scoped)
  - Verifica: TestClient create rule → evaluate → event listabile
- [ ] Job/script schedulato: `compute_and_persist` + evaluate alerts (`scripts/` o compose profile)
  - Verifica: dry-run/test exit 0; documentato in README; nessun side-effect su holdings
- [ ] Notifier opzionale (webhook/email) dietro protocollo; default stub/log
  - Verifica: fake notifier chiamato su breach; senza config → solo persist event
- [ ] Documentare: alert ≠ trade; nessun auto-rebalance
  - Verifica: README o docs nota esplicita
- [ ] UI alerts read-only: vedi §17.7 (React SPA)
  - Verifica: lista rules/events in SPA; nessuna CTA trade/auto-rebalance

---

## 19. Import / export

Obiettivo: CSV holdings con dry-run HITL; export dati. Apply muta holdings solo su conferma esplicita utente.

- [ ] Parser CSV holdings (ticker, quantity, avg_cost, opz. portfolio) in `src/pis/` (servizio dedicato)
  - Verifica: CSV fixture → row parse ok; riga invalida → errore per-riga
- [ ] Endpoint `POST /holdings/import` con `dry_run=true|false`: dry-run report; apply upsert solo se false + auth
  - Verifica: dry-run non scrive DB; apply crea/aggiorna holdings; report errori
- [ ] Export: `GET` CSV/JSON holdings, metrics history, journal entries (portfolio-scoped)
  - Verifica: TestClient export → contenuto atteso; portfolio B non include A
- [ ] UI import CSV (upload + dry-run preview + confirm apply): vedi §17.7 (React SPA)
  - Verifica: UI presente; apply richiede azione esplicita; dry-run non muta DB

---

## 20. Universo asset esteso

Obiettivo: tipi oltre ETF/STOCK. Niente options/derivatives in questo tranche.

- [ ] Estendere `AssetType` in `src/pis/models/enums.py`: `BOND`, `CRYPTO` (+ `CASH` se non già in §14)
  - Verifica: test enum serializzazione; migrazione DB se tipo DB-enum
- [ ] MarketAgent.upsert_asset accetta nuovi tipi; fetch prezzi via adapter (documentare limiti yfinance)
  - Verifica: upsert BOND/CRYPTO; mock fetch → OHLCV store
- [ ] Analytics exposures raggruppano per nuovi tipi/settori senza rompere ETF/STOCK
  - Verifica: portfolio misto → exposures_json chiavi tipo coerenti
- [ ] Documentare in `docs/schema.md` / README: no options, futures, derivatives in questo tranche
  - Verifica: nota limiti presente

---

## 21. Auth multi-utente & ownership

Obiettivo: isolation per utente oltre API-key condivisa. `/health` resta pubblico.

- [ ] Modello `User` (+ API key o credential hash) e ownership `portfolios.owner_user_id` (o tabella link)
  - Verifica: create user + portfolio owned; CRUD round-trip
- [ ] Middleware/deps: risolvere utente da header/key; scope query portfolio/holdings all’owner
  - Verifica: user A non lista holdings/portfolio di B → 404/403; A vede i propri
- [ ] Proteggere write/advise/confirm/import; `/health` e eventuali static pubblici senza auth utente
  - Verifica: senza credenziali → 401 sulle protette; health 200
- [ ] Audit log: record su advise, confirm/reject, mutate holdings (chi, cosa, when)
  - Verifica: dopo advise+confirm, ≥2 audit row con user_id e action
- [ ] Migrazione + doc `docs/schema.md` users/ownership/audit
  - Verifica: schema e `alembic upgrade head` ok su DB test
- [ ] Retrocompat: mode single-tenant (API-key globale) ancora supportato via settings
  - Verifica: con multi-user off, test API esistenti restano verdi

---

## 22. Broker sync read-only (HITL)

Obiettivo: leggere posizioni da broker e proporre sync; applicare solo dopo confirm utente. **Mai** place order.

- [ ] Protocollo `BrokerPositionReader` in `src/pis/agents/market/` (o `brokers/`): lista posizioni normalizzate
  - Verifica: fake broker → posizioni fixture
- [ ] Servizio diff: broker positions vs holdings DB → proposed upserts/deletes (report)
  - Verifica: mismatch fixture → diff con add/update attesi; nessun write finché non confirm
- [ ] Endpoint `POST /brokers/sync/preview` e `POST /brokers/sync/confirm` (confirm applica upsert holdings)
  - Verifica: preview no DB mutate; confirm aggiorna holdings; nessun endpoint place_order
- [ ] Enforce: adapter non espone metodi di trading; grep/test isolation “no order”
  - Verifica: API pubblica reader senza `place_order` / `execute`; test o assertion dir()
- [ ] Documentare HITL sync in README; credenziali broker solo via `.env` / settings
  - Verifica: `.env.example` placeholder senza secret; README flusso preview → confirm

---

## 23. Production readiness

Obiettivo: operabilità oltre laptop; DoD prodotto senza tradire HITL.

- [ ] Rate limiting su write/advise (middleware o dependency); health escluso
  - Verifica: N+1 richieste rapide → 429 su route protetta; health ok
- [ ] Documentare backup/restore volume Postgres + `alembic` in `README.md` o `README_SETUP.md`
  - Verifica: sezione backup presente con comandi copy-paste
- [ ] Checklist deploy (compose prod / reverse proxy / env): file `docs/deploy.md` o sezione README
  - Verifica: checklist elenca DB, migrations, `PIS_API_KEY`, provider LLM/embeddings, no trade
- [ ] Aggiornare README flusso e2e prodotto (portfolio entity → analytics depth → advise → accept/reject → outcome → alerts)
  - Verifica: quick start riflette endpoint nuovi senza citare esecuzione ordini come feature
- [ ] Definition of Done prodotto: `pytest -q` + `pytest -m integration` verdi con fake/stub; CI verde
  - Verifica: suite locale/CI passa senza `OPENAI_API_KEY`
- [ ] Revisione finale filosofia: Python=Math, LLM=Insight, HITL, Memory First — checklist in docs
  - Verifica: `docs/architecture.md` aggiornato con flussi 12–22 rilevanti; nessun path trade automatico
