.PHONY: help up down logs dev test lint format migrate revision

help:            ## Show this help
	@grep -E '^[a-z]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-10s %s\n", $$1, $$2}'

up:              ## Start Postgres + API (+ web app) on http://localhost:8000
	docker compose up --build -d
	@echo "Open http://localhost:8000  ·  API docs: http://localhost:8000/docs"

down:            ## Stop containers
	docker compose down

logs:            ## Follow API logs
	docker compose logs -f api

dev:             ## Run the API locally with SQLite and auto-reload
	cd backend && SWARAI_FRONTEND_DIR=../frontend alembic upgrade head && \
	SWARAI_FRONTEND_DIR=../frontend uvicorn app.main:app --reload

test:            ## Run the test suite
	cd backend && pytest

lint:            ## Lint and format check
	cd backend && ruff check . && ruff format --check .

format:          ## Auto-format
	cd backend && ruff format . && ruff check --fix .

migrate:         ## Apply migrations
	cd backend && alembic upgrade head

revision:        ## New migration from model changes: make revision m="add something"
	cd backend && alembic revision --autogenerate -m "$(m)"
