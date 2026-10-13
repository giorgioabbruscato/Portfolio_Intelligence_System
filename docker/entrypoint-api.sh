#!/bin/sh
# Wait for DB is handled by Compose depends_on (healthy). Run migrations, then API.
set -e

echo "Running alembic upgrade head..."
alembic upgrade head

echo "Starting uvicorn on 0.0.0.0:8000..."
exec uvicorn pis.api.main:app --host 0.0.0.0 --port 8000
