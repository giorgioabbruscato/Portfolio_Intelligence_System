# Portfolio Intelligence System — MVP Tasks

Ordine: Schema → Code → Test → Integration.  
Filosofia: Python = Math, LLM = Insight, Human-in-the-Loop, Memory First.  
Stack: Python 3.11, FastAPI, Pandas, SQLAlchemy, LangChain, PostgreSQL + TimescaleDB + PGVector.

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

- [ ] Creare `README.md` con filosofia (4 punti), install (`pip install -e ".[dev]"`), avvio DB, migrazioni, `uvicorn pis.api.main:app`, URL `/dashboard`
  - Verifica: un lettore nuovo può avviare API + dashboard seguendo solo `README.md`
- [ ] Documentare in `README.md` il flusso HITL via API (fetch → metrics → advise → confirm → journal search) e rimando a `README_SETUP.md` per dettagli Docker
  - Verifica: tabella o lista endpoint con method/path; nessun endpoint trade/order citato come feature
- [ ] Aggiornare `pyproject.toml` `readme` (o nota) se serve; `.env.example` resta allineato alle nuove chiavi della sezione 9
  - Verifica: `.env.example` elenca le variabili usate da embeddings/LLM senza secret reali

### 9.2 CRUD assets / holdings (write path HITL-safe)

- [ ] Aggiungere schemi Pydantic create/update per asset e holding in `src/pis/api/schemas.py`
  - Verifica: validazione payload di esempio (ticker, quantity, avg_cost) ok; quantity negativa → errore
- [ ] Implementare `POST /assets`, `PATCH /assets/{id}`, `DELETE /assets/{id}` in `routes_portfolio.py`
  - Verifica: TestClient create → get → patch → delete; ticker duplicato → 4xx
- [ ] Implementare `POST /holdings`, `PATCH /holdings/{id}`, `DELETE /holdings/{id}`
  - Verifica: TestClient crea holding collegata ad asset; update quantity; delete; FK asset assente → 4xx
- [ ] Garantire che `POST /advisor/advise` e `POST /decisions/confirm` non mutino quantità holdings (regressione)
  - Verifica: test esistente/esteso: count + quantity invariati dopo advise/confirm
- [ ] Nessun endpoint `/trade`, `/order`, `execute_trade`
  - Verifica: grep routes: nessuna route di esecuzione ordini

### 9.3 Embedding provider reale

- [ ] Estendere `get_embedding_provider` in `src/pis/agents/journal/embeddings.py`: `fake` | `openai`
  - Verifica: `fake` invariato; `openai` senza key → errore chiaro tipizzato/documentato
- [ ] Implementare adapter OpenAI dietro `EmbeddingProvider` (dimensione allineata a `EMBEDDING_DIMENSIONS`)
  - Verifica: unit test con mock HTTP/SDK → vettore di lunghezza attesa
- [ ] Wire API journal/decisions: usare factory da settings invece di `FakeEmbeddingProvider()` hardcoded
  - Verifica: con `EMBEDDING_PROVIDER=fake` i test API journal restano verdi
- [ ] Documentare in `docs/schema.md` (nota) allineamento dimensione embedding ↔ colonna PGVector
  - Verifica: nota presente; mismatch documentato come responsabilità del provider

### 9.4 LLM Advisor reale (mockabile)

- [ ] Aggiungere setting `llm_provider` / model name in `src/pis/config.py` + `.env.example`
  - Verifica: test settings con env mock → valori attesi; default sicuro senza key
- [ ] Aggiungere dipendenza chat (es. `langchain-openai`) in `pyproject.toml`
  - Verifica: `pip install -e ".[dev]"` ok
- [ ] Implementare factory LLM in `src/pis/agents/advisor/`: OpenAI se key/provider; altrimenti `static_json_llm` stub
  - Verifica: senza key → stub; con mock LLM → `AdvisorProposal` valido
- [ ] Aggiornare `routes_advisor.py` per usare la factory (dependency override nei test invariato)
  - Verifica: TestClient advise 200; holdings invariati; test prompt-metrics non regredisce

### 9.5 Outcome journal via API

- [ ] Endpoint `PATCH /journal/entries/{id}/outcome` che chiama `JournalAgent.update_outcome`
  - Verifica: TestClient save entry → patch outcome → get/search riflette nuovo `outcome_json`
- [ ] Schema request con `outcome_json` (oggetto JSON); 404 se id assente
  - Verifica: id inesistente → 404; body invalido → 422

### 9.6 Dashboard azioni minime

- [ ] Form upsert holding sulla dashboard (ticker/quantity/avg_cost → API write)
  - Verifica: `GET /dashboard` 200; form presente; submit (TestClient o check markup + route) crea/aggiorna holding
- [ ] Bottone/azione “Advise” che chiama `POST /advisor/advise` e mostra proposta testuale
  - Verifica: markup/script presente; response proposta renderizzata o mostrata senza mutare holdings
- [ ] UI leggera search journal (`GET /journal/search`) sulla dashboard
  - Verifica: input query + risultati (o area risultati) presenti in HTML/JS

### 9.7 Definition of Done (usabilità)

- [ ] `pytest -q` e `pytest -m integration` verdi con provider `fake` / LLM stub
  - Verifica: CI locale senza `OPENAI_API_KEY` passa
- [ ] Flusso manuale documentato in `README.md` (stub o con key opzionale)
  - Verifica: sezione “Quick start end-to-end” nel README

---

## 10. Multi-portfolio reale

- [ ] Aggiornare `docs/schema.md`: `portfolio_id` su `holdings` (e regole FK/default)
  - Verifica: schema doc allineato al modello previsto
- [ ] Migrazione Alembic: colonna `portfolio_id` su `holdings` (default `"default"` per row esistenti)
  - Verifica: `alembic upgrade head` su DB di test; row legacy hanno portfolio_id
- [ ] Modello SQLAlchemy `Holding` + filtri Analytics per `portfolio_id` in `compute_and_persist`
  - Verifica: due portfolio fixture → snapshot/exposures isolati per id
- [ ] API portfolio-scoped: list/create holdings con `portfolio_id`; metrics/advise usano lo stesso id
  - Verifica: TestClient holdings del portfolio A non appaiono in B; metrics A ≠ mix di B

---

## 11. Hardening

- [ ] GitHub Actions: job con Postgres service (o compose) + `pytest` unit; optional integration
  - Verifica: workflow file presente; push/PR trigger documentato
- [ ] Pin o lock dipendenze riproducibili (`pyproject` pins o lockfile)
  - Verifica: install pulito da lock/pins documentato in README
- [ ] Tooling qualità minimo: ruff (e/o mypy) in dev extras + comando documentato
  - Verifica: `ruff check src tests` (o equiv.) esegue senza crash sul tree attuale
- [ ] Auth API-key minima (header) su write/advise; `/health` pubblico
  - Verifica: senza key → 401 sulle route protette; con key → 200; health senza key ok
- [ ] Script/job schedulato documentato per `scripts/fetch_prices.py` (cron example o compose profile)
  - Verifica: README o `scripts/` con esempio cron/compose; dry-run o test exit 0 invariato
