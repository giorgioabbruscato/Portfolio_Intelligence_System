# Database setup (Docker)

Local PostgreSQL with TimescaleDB and PGVector via Docker Compose. The default Compose file also builds/runs the **API + SPA** (`api` service). Use `docker compose up -d db` when you only need the database (CI, host uvicorn).

## Prerequisites

- Docker and Docker Compose

## Full stack (db + API + SPA)

```bash
cp .env.example .env
make up                # or: docker compose up -d --build
# Health: http://127.0.0.1:8000/health
# SPA:    http://127.0.0.1:8000/app/
make down
```

The API container runs `alembic upgrade head` on start and serves `frontend/dist` at `/app`.

## First-time setup (DB only)

1. Copy env file:

```bash
cp .env.example .env
```

2. Start the database:

```bash
docker compose up -d db
```

3. Wait until healthy:

```bash
docker compose ps
```

4. Verify extensions (optional):

```bash
docker compose exec db psql -U pis -d pis -c '\dx'
```

You should see `timescaledb` and `vector` listed.

## Stop

```bash
docker compose down
```

Data in the `pis_pgdata` volume is kept.

## Reset (wipe data)

```bash
docker compose down -v
```

This removes the volume. The next `docker compose up -d` re-runs `docker/init/01_extensions.sql`. After a wipe, re-apply schema with `alembic upgrade head` from the repo root (venv activated, `DATABASE_URL` pointing at the Compose DB).

## Backup and restore

Postgres data lives in the Compose volume `pis_pgdata` (mounted at `/home/postgres/pgdata/data` in the `db` service). Prefer a **logical dump** for day-to-day backups; use a volume archive only when you need a cold copy of the whole data directory.

Defaults below match Compose: user/db `pis`, service name `db`. Adjust `-U` / `-d` if you changed `POSTGRES_*` in `.env`.

### Logical backup (`pg_dump`)

With the DB container healthy:

```bash
mkdir -p backups
docker compose exec -T db pg_dump -U pis -d pis --format=custom > "backups/pis_$(date +%Y%m%d_%H%M%S).dump"
```

Plain SQL alternative (larger, editable):

```bash
mkdir -p backups
docker compose exec -T db pg_dump -U pis -d pis > "backups/pis_$(date +%Y%m%d_%H%M%S).sql"
```

Keep `backups/` out of git (local only). Dumps may contain portfolio holdings and journal text — treat them like secrets.

### Logical restore (`pg_restore` / `psql`)

Stop the API (and any writers) first so nothing races the restore. Then, for a custom-format dump:

```bash
# Optional: wipe and recreate a clean DB volume, then bring db back up
docker compose down -v
docker compose up -d
docker compose ps   # wait until healthy

# Restore into empty DB (extensions are re-created by docker/init)
cat backups/pis_YYYYMMDD_HHMMSS.dump | docker compose exec -T db pg_restore -U pis -d pis --clean --if-exists --no-owner
```

For a `.sql` dump:

```bash
cat backups/pis_YYYYMMDD_HHMMSS.sql | docker compose exec -T db psql -U pis -d pis
```

### Volume archive (cold copy)

Only when the DB is stopped (`docker compose down`), so files are consistent:

```bash
mkdir -p backups
docker compose down
# Resolve the full volume name (project prefix varies)
docker volume ls | grep pis_pgdata
docker run --rm \
  -v "$(docker volume ls -q | grep pis_pgdata | tail -1)":/data:ro \
  -v "$(pwd)/backups:/backup" \
  alpine tar czf /backup/pis_pgdata_$(date +%Y%m%d_%H%M%S).tgz -C /data .
docker compose up -d
```

Restore a volume tarball only onto an **empty** `pis_pgdata` (or after `docker compose down -v`), then `docker compose up -d`. Prefer logical dump/restore unless you know you need a byte-for-byte data directory.

### Alembic after backup / restore

Schema is owned by Alembic (`alembic/` + `alembic.ini`). From the repo root with the venv active and `DATABASE_URL` set (same host/port as in `.env`, typically `localhost:5433`):

| Situation | Command |
|-----------|---------|
| Fresh volume / after `down -v` / empty DB | `alembic upgrade head` |
| Logical restore that includes `alembic_version` and matches this checkout | No migration needed; verify with `alembic current` |
| Restored data is older than this checkout’s migrations | `alembic upgrade head` |
| Code older than the restored `alembic_version` | Check out a matching git revision, or restore a dump taken with that revision — do not force-stamp casually |

Useful checks:

```bash
alembic current
alembic history -v
alembic upgrade head
```

Never use Alembic (or restore) to place trades — migrations only change schema; holdings change only via explicit HITL write paths.

For exposing the API beyond a laptop (auth, providers, reverse proxy, no-trade checklist), see [`docs/deploy.md`](docs/deploy.md).

## Scheduled price fetch (optional)

`fetch-prices` / `run-alerts` are profile-gated and do **not** start with plain `docker compose up -d`. To run a one-shot MarketAgent fetch via the `fetch` profile:

```bash
FETCH_TICKER=SPY FETCH_PERIOD=5d docker compose --profile fetch run --rm fetch-prices
```

Host cron examples: [`scripts/crontab.example`](scripts/crontab.example). Overview: [`README.md`](README.md#scheduled-price-fetch).
