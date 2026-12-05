# Backend base + basic frontend — short design (approved 2026-12-05)

## Intent
Timur owns the skeleton, CI, the rules engine and the frontend. The team needs a runnable
skeleton on mocks fast, so Pasha (AI/RAG) and Oleg (canton parser, integration) can plug in.
Timur wants to see progress early: backend base first, then a basic frontend, then the
real engine and integration, then the full UI and design.

## Order
1. **Backend base** (this doc, detailed).
2. **Basic frontend**: Next.js + TS + Tailwind + shadcn/ui + next-intl (de, fr). One slice:
   new assessment → overview cards from `/api/assess` (B2 mock) → details with citation →
   DE/FR switch re-renders the same result.
3. Real engine + integration with Pasha and Oleg.
4. Full frontend and design.

## Approaches considered (database)
- **No local DB now (chosen).** Engine reads a JSON knowledge snapshot (PLAN §4); DB-facing
  code (migrations, `/api/health` DB check) is verified in CI against a `pgvector/pgvector:pg16`
  service container. Real DB is plugged in once Neon vs local is agreed with Pasha.
- Docker Desktop locally: heavy install, admin rights, not needed for the engine.
- Postgres in WSL: needs sudo inside WSL, same value as CI for now.

## Step 1 scope
- `services/api` as a uv project (Python 3.12): FastAPI, pydantic, pydantic-settings,
  PyYAML, openpyxl, pytest, ruff, httpx. Settings read the root `.env`.
- `services/api/contracts/`: Pydantic models from PLAN §3/§4 (profile, VaccinationRecord,
  VaccineAssessment with calculation trace, AssessResult, citations, ParsedQuestion with
  Pasha's fields `intent, vaccines, age, canton, conds, asks, q_de`, booklet draft entry
  `sec, d_raw, d, prod, lot, src, note, conf`, CantonRule/CantonConditions per the format
  proposed to Oleg in docs/agents/chat.md 01:31) and seam-function stubs
  (`engine.assess`, `snapshot.load`, `booklet.extract`, `questions.parse`, `kb.search`,
  `rag.answer`) returning B2 mocks.
- `services/api/app/`: all endpoints from PLAN §3 incl. `/api/admin/*`, validating input by
  contract and calling the stubs; `GET /api/health` (DB optional: reports `db: "unconfigured"`
  when `DATABASE_URL` is empty); `Server-Timing` header; no personal data in logs.
- `services/api/engine/`, `rules/`, `updater/`: empty packages for now.
- B2 mock fixture in `services/api/tests/fixtures/b2/` (not `eval/`, which is Pasha's).
- Root `Makefile` (`api`, `test`, `lint`, `dev-web`, stubs for `migrate`/`seed`/`ingest`),
  `.gitignore` fixed, GitHub Actions CI: ruff + pytest for api.
- Not in step 1: Auth.js, admin UI, PWA, docker-compose for web.

## Constraints
- English in code, comments, docstrings, commits. Code on branch `timur`.
- Do not touch `services/api/llm/` or `eval/` (Pasha). No real keys committed.
- Frontend env: load root `.env` via `@next/env` `loadEnvConfig` in `next.config` (no symlink).

## Left to the builder
Exact model field names beyond those listed, mock content for B2 (from PLAN §1.5), file layout
inside packages.
