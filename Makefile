.DEFAULT_GOAL := help
.PHONY: help up down logs smoke dev install format lint test check types

help: ## List the commands
	@grep -E '^[a-z]+:.*## ' $(MAKEFILE_LIST) | awk -F ':.*## ' '{printf "  %-9s %s\n", $$1, $$2}'

up: ## Build and start the local stack on http://localhost:8080
	docker compose up --build -d

down: ## Stop the local stack
	docker compose down

logs: ## Follow the api logs
	docker compose logs -f api

smoke: ## Check the running stack from the outside
	python3 scripts/smoke.py

dev: export SAHANA_DATABASE_URL = postgresql+asyncpg://sahana:sahana@localhost:55432/sahana
dev: export SAHANA_DATABASE_MIGRATION_URL = $(SAHANA_DATABASE_URL)
dev: export SAHANA_QDRANT_URL = http://localhost:56333
dev: export SAHANA_AUTH_CODE_DELIVERY = demo
dev: export SAHANA_AUTH_COOKIE_SECURE = false
dev: export SAHANA_SEED_DEMO_DATA = true
dev: ## Run the api with reload on port 8000 (then `npm run dev` in apps/web)
	docker compose -f docker-compose.yml -f docker-compose.override.yml -f docker-compose.dev.yml \
		up -d --wait postgres qdrant
	cd apps/api && uv run python -m sahana_api.bootstrap && uv run uvicorn sahana_api.main:app --reload

install: ## Install dependencies for both apps
	cd apps/api && uv sync --extra dev
	cd apps/web && npm ci

format: ## Format both apps
	cd apps/api && uv run ruff check --fix && uv run ruff format
	cd apps/web && npm run format

lint: ## Lint and type-check both apps
	cd apps/api && uv run ruff check && uv run ruff format --check && uv run mypy
	cd apps/web && npm run lint && npm run format:check && npx tsc --noEmit

test: ## Run every test
	cd apps/api && uv run pytest
	cd apps/web && npm test

check: lint test ## Everything CI checks before the stack test

types: ## Regenerate the web client's API types
	cd apps/api && uv run python -m sahana_api.openapi ../web/openapi.json
	cd apps/web && npm run gen:api
