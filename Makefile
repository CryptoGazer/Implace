# Dev commands. Run from the repo root. Windows: make via winget (ezwinports.make) or WSL.
API := services/api

.PHONY: api test lint fmt dev-web migrate seed ingest api-types

api:  ## FastAPI with auto-reload on :8000
	cd $(API) && uv run uvicorn app.main:app --reload --port 8000

test:
	cd $(API) && uv run pytest -q

lint:
	cd $(API) && uv run ruff check . && uv run ruff format --check .

fmt:
	cd $(API) && uv run ruff format . && uv run ruff check --fix .

dev-web:
	pnpm --dir apps/web dev

migrate:  ## Apply db/migrations to DATABASE_URL (root .env)
	cd $(API) && uv run python -m app.db.migrate

seed:  ## Source registry from data/04_Sources_metadata.xlsx + empty snapshot snap-0000
	cd $(API) && uv run python -m app.db.seed

ingest:  ## Official PDFs -> versions, chunks, embeddings -> active snapshot (needs NEBIUS_API_KEY)
	cd $(API) && uv run python -m kb.ingest

api-types:  ## Regenerate apps/web TS types from the FastAPI OpenAPI schema
	cd $(API) && uv run python -c "import json; from app.main import app; print(json.dumps(app.openapi(), indent=1))" > ../../apps/web/openapi.json
	pnpm --dir apps/web exec openapi-typescript openapi.json -o src/lib/api-types.ts
