# Backend Base Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A runnable FastAPI skeleton in `services/api` with the team contract (Pydantic models + seam stubs), every PLAN §3 endpoint answering with the B2 mock, health check, timing header, Makefile and CI.

**Architecture:** Top-level Python packages inside `services/api` (`app`, `contracts`, `engine`, `rules`, `updater`), run with uv, no install step (`package = false`, pytest `pythonpath = ["."]`). Routes validate input with contract models and call stub functions; stubs return a B2 fixture loaded from JSON and validated by the same models. No DB needed locally.

**Tech Stack:** Python 3.12, uv, FastAPI, pydantic v2, pydantic-settings, PyYAML, openpyxl, pytest, httpx, ruff; GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-12-05-backend-base-design.md`

## Global Constraints

- English in code, comments, docstrings, commit messages. No co-author lines. Work on branch `timur`.
- Do not create or edit `services/api/llm/`, `eval/`, `db/migrations/` (Pasha's). Do not create `.env.example` (Pasha has it, not pushed yet); settings must work with no `.env` at all.
- Settings read `../../.env` relative to `services/api` (repo root `.env`), env vars override.
- Vaccine ids: `influenza, covid19, tbe, zoster, dtp, pneumococcal, men_acwy, men_b, rsv` (+ bonus `mmr, hepb, hepa, hpv`).
- Status codes exactly as PLAN §4: vaccination `UP_TO_DATE, BOOSTER_DUE, CATCH_UP_NEEDED, SERIES_IN_PROGRESS, NOT_INDICATED, INFO_MISSING, UNREADABLE_ENTRY`; permission `ALLOWED, ALLOWED_WITH_CONDITIONS, FOLLOW_UP_ONLY, NOT_ALLOWED, CONFLICT, UNKNOWN`; coverage `COVERED, COVERED_ONLY_WITH_MEDICAL_ORDER, NOT_COVERED, UNKNOWN`.
- Every response model that answers a user carries `snapshot_id: str`.
- No personal data in logs (log method, path, status, duration only).

## Review Focus

1. Request with unknown vaccine id or status string → 422, not 500. (Task 2 test `test_unknown_vaccine_rejected`, Task 4 test `test_assess_rejects_bad_input`.)
2. No `.env` file and empty `DATABASE_URL` → app starts, `/api/health` says `db: "unconfigured"`, status 200. (Task 4 `test_health_without_db`.)
3. B2 fixture drifting from the contract → test fails at load, not at the frontend. (Task 3 `test_b2_fixture_validates`.)
4. Engine output must contain no free text, only codes (PLAN §4). (Task 2 `test_assessment_has_no_text_fields`.)
5. `Server-Timing` present on every API response incl. errors. (Task 4 `test_server_timing_on_404`.)

---

### Task 1: uv project, package layout, gitignore

**Files:**
- Create: `services/api/pyproject.toml`, `services/api/{app,contracts,engine,rules,updater,tests}/__init__.py`, `services/api/tests/test_smoke.py`
- Modify: `.gitignore` (replace the broken `.DS_Storeтак ` line)

**Interfaces:** Produces: `cd services/api && uv run pytest` and `uv run ruff check .` work.

- [ ] **Step 1:** `pyproject.toml`: `requires-python = ">=3.12,<3.13"`, deps `fastapi, uvicorn[standard], pydantic>=2, pydantic-settings, pyyaml, openpyxl`; dev group `pytest, httpx, ruff`; `[tool.uv] package = false`; `[tool.pytest.ini_options] pythonpath = ["."]`; ruff `line-length = 100`, `target-version = "py312"`.
- [ ] **Step 2:** `tests/test_smoke.py::test_packages_import` imports `app, contracts, engine, rules, updater`.
- [ ] **Step 3:** `.gitignore` lines: `.DS_Store`, `.env`, `.venv/`, `__pycache__/`, `.pytest_cache/`, `.ruff_cache/`, `node_modules/`, `.next/`; `git rm --cached .DS_Store`.
- [ ] **Step 4:** Run `uv run pytest -q` → 1 passed; `uv run ruff check .` → clean.
- [ ] **Step 5:** Commit `Add API project skeleton with uv and package layout`.

### Task 2: Contract models

**Files:**
- Create: `services/api/contracts/{__init__,enums,records,assess,questions,booklet,citations,cantons,admin}.py`
- Test: `services/api/tests/test_contracts.py`

**Interfaces:** Produces (all re-exported from `contracts`):
- `enums`: `VaccineId, VaccinationStatus, Permission, Coverage, DoctorReason` (`PREGNANCY, IMMUNODEFICIENCY, UNKNOWN_STATUS, CATCH_UP_BASIC_DTP, CANTON_EXCLUSION_AUTOIMMUNE, ANAPHYLAXIS_HISTORY`), `Lang` (`de, fr, it, rm, en`), `DatePrecision` (`day, month, year`), `Evidence` (`documented, self_reported, transcribed`) — all `StrEnum`.
- `records.Profile(birth_date: date, sex: Literal["f","m","x"] | None, residence_canton: str | None, conditions: list[str] = [], pregnant: bool | None = None)`; `records.VaccinationRecord` with the PLAN §3 fields (`id, antigens: list[VaccineId], product_raw, date_raw, date, date_precision, source, evidence, confidence, page, bbox, flags, confirmed_by_user`).
- `citations.Citation(id: str, doc: str, version: str, date: str, page: int | None, section: str | None, quote: str)`.
- `assess`: `CalcStep(step: str, value: str, rule_id: str | None = None)`; `VaccineAssessment(vaccine, status, due_date: date | None, permission, coverage, doctor_required: bool, doctor_reasons: list[DoctorReason], reasons: list[str], rule_ids: list[str], calculation: list[CalcStep], citations: list[str], conflicts: list[str])` with `model_config = ConfigDict(extra="forbid")`; `FollowUpQuestion(id: str, fact: str, priority: int)`; `Conflict(id, vaccine, sources: list[str], resolution: str)`; `AssessRequest(profile, records, as_of: date, pharmacy_canton: str)`; `AssessResult(vaccines, questions, conflicts, citations: dict[str, Citation], snapshot_id)`.
- `questions.ParsedQuestion(intent, vaccines: list[VaccineId], age: int | None, canton: str | None, conds: list[str], asks: list[str], q_de: str)`; `AskRequest(question, lang, profile: Profile | None)`; `AskResult(kind: Literal["rules","rag","unknown"], answer: str, citations: list[Citation], snapshot_id)`.
- `booklet.BookletEntryDraft(sec, d_raw, d: date | None, prod, lot, src, note, conf: float)` (Pasha's draft fields, all optional except `conf`); `ExtractResult(entries: list[VaccinationRecord], warnings: list[str], snapshot_id)`.
- `cantons`: `CantonPermission` (`allowed, not_listed, follow_up_only`), `Prescription` (`none_if_general_conditions, doctor_only, first_dose_doctor`), `SourceRef(title, url, date_raw)`, `CantonRule(canton, vaccine: str, permission, min_age: int | None, prescription, note: str | None, pharmasuisse_permission, status: str, source)`, `CantonConditions(canton, name, general_conditions, source, second_check, status)`, `NationalRule(topic, rule, source)`, `CantonData(rules, conditions, national)`. `vaccine` in `CantonRule` uses the canton-table ids (`influenza, covid19, tbe, zoster, dtp, pneumococcal, meningococcal, rsv`) as `CantonVaccine` enum.
- `admin`: `SourceInfo(id, title, version, date, last_checked_at: datetime | None, badge: str | None)`, `CheckResult(changed: bool, change_id: str | None)`, `ChangeDetail(id, diff: dict, summary: str, impact: dict)`, `SnapshotRef(snapshot_id)`; `ExplainerResult(text: str, audio_url: str | None, snapshot_id)`; `SourceChunk(doc, version, date, page, section, text)`.

- [ ] **Step 1: tests**
  - `test_unknown_vaccine_rejected`: `VaccineAssessment(vaccine="flu", ...)` raises `ValidationError`.
  - `test_assessment_has_no_text_fields`: `VaccineAssessment(..., text="x")` raises `ValidationError` (extra forbidden).
  - `test_canton_rule_roundtrip`: AG influenza row from chat.md proposal (`permission="allowed", min_age=16, prescription="none_if_general_conditions", source.date_raw="11.06.2026"`) dumps and reloads equal.
  - `test_assess_result_requires_snapshot_id`.
- [ ] **Step 2:** `uv run pytest tests/test_contracts.py -q` → fails (ImportError).
- [ ] **Step 3:** Implement the models above.
- [ ] **Step 4:** Tests pass, ruff clean.
- [ ] **Step 5:** Commit `Add shared contract models`.

### Task 3: B2 fixture and seam stubs

**Files:**
- Create: `services/api/tests/fixtures/b2/{records.json,assess.json,ask.json}`, `services/api/contracts/fixtures.py`, `services/api/contracts/seams.py`
- Test: `services/api/tests/test_seams.py`

**Interfaces:**
- Consumes: Task 2 models.
- Produces in `contracts.seams` (bodies are stubs returning the B2 mock; owners replace bodies only):
  `assess(profile: Profile, records: list[VaccinationRecord], as_of: date, pharmacy_canton: str, snapshot: Snapshot | None = None) -> AssessResult` (Timur),
  `load_snapshot() -> Snapshot` (Timur; `Snapshot(id: str)` for now),
  `extract_booklet(images: list[bytes]) -> ExtractResult`, `parse_question(text: str, lang: Lang) -> ParsedQuestion`, `search_kb(query: str, query_de: str, as_of: date, vaccines: list[VaccineId]) -> list[SourceChunk]`, `answer_rag(question: str, lang: Lang, chunks: list[SourceChunk]) -> AskResult` (Pasha).
  `contracts.fixtures.load_b2() -> B2Fixture(records, assess, ask)`; mock `snapshot_id = "mock-b2"`.

- [ ] **Step 1: tests**
  - `test_b2_fixture_validates`: `load_b2()` returns models; `len(assess.vaccines) == 7`.
  - `test_b2_key_statuses`: dtp `BOOSTER_DUE` due `2024-09-07`; zoster `SERIES_IN_PROGRESS` due `2026-12-15` with ≥3 calculation steps; pneumococcal `permission == CONFLICT`, `doctor_required is True`; rsv `INFO_MISSING`, `coverage == NOT_COVERED`; tbe `INFO_MISSING`.
  - `test_assess_stub_returns_b2`.
- [ ] **Step 2:** Run → fail.
- [ ] **Step 3:** Write fixtures from PLAN §1.5 B2 (Pierre-Alain Rochat is fictional data from the GSK pack; birth date 1959-08-02, NE, as_of 2026-12-05): dtp records 1977 (year, `transcribed`), 1984-05-14, 2004-09-07; influenza 2024-10-21, 2025-11-03 → `BOOSTER_DUE`; covid19 2025-11-03 → `BOOSTER_DUE`; zoster 2026-10-15 → `SERIES_IN_PROGRESS` 2026-12-15 (calc: last_dose, add +2 months, due); pneumococcal none → `CATCH_UP_NEEDED`, `CONFLICT`; rsv → `INFO_MISSING`, `NOT_ALLOWED`, `NOT_COVERED`; tbe → `INFO_MISSING`. Citations dict with D01 p.15 dT interval quote and the NE canton rule. One follow-up question `rsv_high_risk`.
- [ ] **Step 4:** Tests pass.
- [ ] **Step 5:** Commit `Add B2 mock fixture and seam function stubs`.

### Task 4: FastAPI app, routes, health, timing

**Files:**
- Create: `services/api/app/{main,settings,timing,health}.py`, `services/api/app/routes/{__init__,assess,booklet,ask,sources,explainer,admin}.py`
- Test: `services/api/tests/test_api.py`

**Interfaces:**
- Consumes: Task 3 seams, Task 2 models.
- Produces: `app.main.app`; `app.settings.Settings` (`database_url: str = ""`, `nebius_api_key: str = ""`, `nebius_base_url`, model names, `embed_dim: int = 1024`, `cors_origins: list[str] = ["http://localhost:3000"]`), `get_settings()` cached.
  Endpoints (all under `/api`): `POST /assess` (`AssessRequest → AssessResult`), `POST /booklet/extract` (multipart `images: list[UploadFile]` → `ExtractResult`), `POST /ask` (`AskRequest → AskResult`), `GET /source/{chunk_id}` (`SourceChunk`, 404 if unknown), `GET /explainer/{vaccine}?lang=` (`ExplainerResult`), `GET /admin/sources`, `POST /admin/sources/{id}/check`, `POST /admin/versions`, `GET /admin/changes/{id}`, `POST /admin/changes/{id}/approve`, `POST /admin/snapshots/{id}/activate`, `GET /health` → `{status: "ok", db: "ok"|"unconfigured"|"error", vector: bool | None}`.

- [ ] **Step 1: tests** (`fastapi.testclient.TestClient`)
  - `test_health_without_db`: with `DATABASE_URL=""` → 200, `db == "unconfigured"`.
  - `test_assess_returns_b2`: post B2 request → 200, `snapshot_id == "mock-b2"`, 7 vaccines.
  - `test_assess_rejects_bad_input`: `pharmacy_canton` missing → 422.
  - `test_server_timing_header` on `/api/health`, and `test_server_timing_on_404` on `/api/source/nope`.
  - `test_openapi_lists_all_routes`: the 12 paths above present in `/openapi.json`.
  - `test_cors_allows_localhost_3000`.
- [ ] **Step 2:** Run → fail.
- [ ] **Step 3:** Implement. Timing: pure ASGI/HTTP middleware adding `Server-Timing: app;dur=<ms>` and logging `method path status ms`. Health: if `database_url` empty → `unconfigured` without importing a DB driver.
- [ ] **Step 4:** `uv run pytest -q` all green; `uv run uvicorn app.main:app --port 8000` and `curl localhost:8000/api/health` → ok.
- [ ] **Step 5:** Commit `Add FastAPI app with contract endpoints on mocks`.

### Task 5: Makefile and CI

**Files:**
- Create: `Makefile`, `.github/workflows/ci.yml`, `README.md` (run section only, short)

- [ ] **Step 1:** Makefile targets: `api` (uvicorn reload on :8000), `test`, `lint`, `dev-web` (`pnpm --dir apps/web dev`), `migrate`/`seed`/`ingest` print "not implemented yet (owner: ...)" and exit 0.
- [ ] **Step 2:** CI on push and PR: job `api` — checkout, `astral-sh/setup-uv`, `uv sync` in `services/api`, `uv run ruff check .`, `uv run pytest -q`.
- [ ] **Step 3:** `make test` and `make lint` locally → green.
- [ ] **Step 4:** Commit `Add Makefile and CI for the API`, push `timur`, check the Actions run is green (`gh run list` if gh is installed, else the web UI).
