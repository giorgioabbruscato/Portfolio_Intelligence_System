# Database setup (Docker)

Local PostgreSQL with TimescaleDB and PGVector via Docker Compose.

## Prerequisites

- Docker and Docker Compose

## First-time setup

1. Copy env file:

```bash
cp .env.example .env
```

2. Start the database:

```bash
docker compose up -d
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

This removes the volume. The next `docker compose up -d` re-runs `docker/init/01_extensions.sql`.

## Scheduled price fetch (optional)

Plain `docker compose up -d` only starts `db`. To run a one-shot MarketAgent fetch via the `fetch` profile:

```bash
FETCH_TICKER=SPY FETCH_PERIOD=5d docker compose --profile fetch run --rm fetch-prices
```

Host cron examples: [`scripts/crontab.example`](scripts/crontab.example). Overview: [`README.md`](README.md#scheduled-price-fetch).
