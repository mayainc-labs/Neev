# BricksPrime ERP — one entry point for every common action.
# Run `make help` to see the targets.

.DEFAULT_GOAL := help
BACKEND  := backend
FRONTEND := frontend

.PHONY: help install db-up db-down dev-backend dev-frontend migrate migration \
        test test-backend test-frontend lint typecheck check gen-client build-frontend

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2}'

install: ## Install backend and frontend dependencies
	cd $(BACKEND) && uv sync
	cd $(FRONTEND) && npm install

db-up: ## Start PostgreSQL in Docker
	docker compose up -d db

db-down: ## Stop PostgreSQL
	docker compose down

dev-backend: ## Run the FastAPI server on port 8000
	cd $(BACKEND) && uv run fastapi dev app/main.py --port 8000

dev-frontend: ## Run the Next.js server on port 3000
	cd $(FRONTEND) && npm run dev

migrate: ## Apply all database migrations
	cd $(BACKEND) && uv run alembic upgrade head

migration: ## Create a migration: make migration m="short description"
	cd $(BACKEND) && uv run alembic revision --autogenerate -m "$(m)"

test-backend: ## Run backend tests
	cd $(BACKEND) && uv run pytest

test-frontend: ## Run frontend unit tests
	cd $(FRONTEND) && npm run test

test: test-backend test-frontend ## Run all tests

lint: ## Run linters and the module boundary check
	cd $(BACKEND) && uv run ruff check . && uv run ruff format --check . && uv run lint-imports
	cd $(FRONTEND) && npm run lint

typecheck: ## Run type checks
	cd $(BACKEND) && uv run mypy app
	cd $(FRONTEND) && npm run typecheck

build-frontend: ## Build the Next.js app for production
	cd $(FRONTEND) && npm run build

gen-client: ## Generate the TypeScript API client from the FastAPI OpenAPI schema
	./scripts/gen-client.sh

check: lint typecheck test ## Run every check. Every task must end with this command
