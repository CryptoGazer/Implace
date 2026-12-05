# Trusted Vaccine Navigator

GSK case, START Hack League Zürich 2026. Team plan: [PLAN.md](PLAN.md). Case brief: [TRACK.md](TRACK.md).

## Run the API (5 minutes)

Needs [uv](https://docs.astral.sh/uv/) and `make` (Windows: `winget install ezwinports.make`).

```bash
make api      # http://localhost:8000/docs
make test
make lint
make dev-web  # http://localhost:3000 (needs pnpm: npm i -g pnpm)
make api-types  # after changing contracts
```

Database: set `DATABASE_URL` (Neon, see docs/agents/consensus.md) in the root `.env`, then `make migrate && make seed`.
Endpoints still work without it: they answer with the booklet B2 mock and `/api/health`
reports `db: "unconfigured"` until `DATABASE_URL` is set in the root `.env`.

## Layout

- `apps/web` — Next.js UI (Timur). Locale (DE/FR) lives in client state; types come from `make api-types`.
- `services/api/contracts` — shared models and seam functions (`seams.py`); change only together.
- `services/api/app` — FastAPI routes, settings, timing.
- `services/api/engine`, `rules`, `updater` — rules engine (Timur).
- `services/api/llm`, `booklet`, `kb`, `eval`, `db/migrations` — AI and knowledge base (Pasha).
