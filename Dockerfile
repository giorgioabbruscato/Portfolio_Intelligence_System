# Multi-stage: Vite SPA build + FastAPI (serves frontend/dist at /app).
# Proposals only — no trade execution.

# --- Frontend build ---
FROM node:20-alpine AS frontend
WORKDIR /frontend

COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

COPY frontend/ ./
# Empty = same-origin API calls from the SPA (see frontend/src/api/client.ts).
ARG VITE_API_BASE_URL=
ENV VITE_API_BASE_URL=$VITE_API_BASE_URL
RUN npm run build

# --- API runtime ---
FROM python:3.11-slim AS api
WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml README.md ./
COPY src/ ./src/
COPY alembic.ini ./
COPY alembic/ ./alembic/

RUN pip install --no-cache-dir .

COPY --from=frontend /frontend/dist ./frontend/dist
COPY docker/entrypoint-api.sh /entrypoint-api.sh
RUN chmod +x /entrypoint-api.sh

ENV SERVE_FRONTEND=true \
    FRONTEND_DIST_DIR=frontend/dist \
    PYTHONUNBUFFERED=1

EXPOSE 8000
ENTRYPOINT ["/entrypoint-api.sh"]
