# Portfolio Intelligence System — one-liner stack helpers.
# Full stack (db + api/SPA): make up
# DB only (CI / local pytest): docker compose up -d db

.PHONY: help up down logs ps build

help:
	@echo "PIS Docker stack"
	@echo "  make up     - build and start db + api (SPA at /app/)"
	@echo "  make down   - stop containers"
	@echo "  make logs   - follow api logs"
	@echo "  make ps     - compose status"
	@echo "  make build  - rebuild api image"

up:
	docker compose up -d --build

down:
	docker compose down

logs:
	docker compose logs -f api

ps:
	docker compose ps

build:
	docker compose build api

.DEFAULT_GOAL := help
