# Implace — the vaccination navigator for Swiss pharmacies

GSK case, START Hack Zurich 2026. Live demo: **<https://implace.xyz>** (pharmacist sign-in).

A pharmacist asks in their own words — in German, French, Italian or English — photographs the
customer's vaccination booklet and answers a few follow-up questions. Implace answers for each
vaccine: is it due and from when, may this pharmacy give it in this canton, who pays, and why —
with verbatim quotes from the official documents (Swiss vaccination plan, KLV, cantonal rules).
The customer gets a memo on their phone through a QR code. Nothing about the person is stored.

## How it works

**The models read, the code decides.** Language models turn the messy inputs (handwriting, a
question in four languages, long PDFs) into strict codes and quotes; a deterministic rules engine
makes every decision, so the answer is the same in every language, repeatable and traceable to a
source.

```text
Pharmacist (web or iPad)
   │  question · booklet photos · follow-up answers
   ▼
Caddy (HTTPS, one origin)
   ├── /api/*  → FastAPI: sign-in, question parsing, rules engine, booklet reading, RAG
   └── the rest → Next.js counter
FastAPI ──► Nebius AI Studio: language, vision and embedding models
        └─► Postgres + pgvector (Neon): document chunks and vectors, cantonal rules, snapshots
```

1. **The question is parsed** while the pharmacist photographs the booklet: intent, vaccines,
   age, canton, conditions, and a German translation for search (model + glossary in code).
2. **The booklet is read** by a vision model, all pages in parallel; code turns the rows into
   records (dates, vaccines, "self-reported" marks) and asks the pharmacist about uncertain ones.
3. **The rules engine decides** per vaccine (YAML rules with verbatim citations + Python logic,
   the cantonal table as data). Missing facts become one follow-up question at a time.
4. **The documents answer** in parallel: hybrid search over the official PDFs, a short answer
   whose every sentence carries a quote that code verifies against the source text.
5. **The answer screen**: one syringe per vaccine (green: give it here now; grey: needed but not
   here or not yet; empty: nothing to give), a visit plan, the documents' answer, the memo's QR.

## Repository

| Path | What |
| --- | --- |
| `apps/web` | Next.js 16 counter and the Implace design system (`components/implace`) |
| `apps/Implace` | Native SwiftUI iPad app: the same counter, steps and API; UI tests |
| `services/api/app` | FastAPI routes, sign-in, settings, cantonal answers |
| `services/api/contracts` | Shared data models (the API's OpenAPI schema is generated from them) |
| `services/api/engine`, `rules` | Rules engine and rule files with citations |
| `services/api/cantons` | Cantonal table parser and snapshot |
| `services/api/llm` | Model client with fallbacks, question parsing, facts, glossary, RAG |
| `services/api/booklet` | Booklet photos → records |
| `services/api/kb` | PDF → chunks → embeddings, hybrid search, knowledge snapshots |
| `services/api/updater` | Knowledge update center: sources, versions, snapshots |
| `db/migrations` | Database schema |
| `deploy` | Docker Compose, Caddy, one-command deploy |
| `eval` | Accuracy and latency suites (parsing, RAG, booklets, multi-turn context, load) |
| `docs` | [Models](docs/models.md), [bugs](docs/bugs.md), [deploy](docs/deploy-vultr.md), design system |

## Models (Nebius AI Studio, open models)

| Task | Primary | Fallback |
|---| --- | --- |
| Question parsing and facts | DeepSeek-V4.1-Flash-1017-fast | Inkling-2-Small |
| Answer from the documents (RAG) | DeepSeek-V4.1-Flash-1017-fast | Kimi-K3.1-Pro (also a second reading) |
| Booklet photos | Qwen3.8-27B | Nemotron-3.5-Super-VL |
| Embeddings | Qwen3-Embedding-8B (1024 dimensions) | — |

Chosen by measurement: 16 models, four rounds, about 2,300 calls in the final suite — see
[docs/models.md](docs/models.md).

## Results

- A whole customer (booklet + 2 questions + documents' answer, 5 customers at once): **5.6 s**
  median, 10.5 s p95 — the case allows 30 s.
- **$0.009 per customer**: $100 of credits ≈ 11,000 consultations.
- Booklets: 66 of 68 entries fully right on clean photos, 92 % of dates on phone-like photos,
  all 8 traps; an expiry date on a sticker never taken for a vaccination date.
- Questions: all facts right in 100 % of the check questions with the glossary (model alone: 88 %).
- Documents: every claim with a verbatim, verified quote; 0 invented answers to questions
  outside the sources; DE / FR / IT / EN at the same accuracy.

## Run it locally

Needs [uv](https://docs.astral.sh/uv/), [pnpm](https://pnpm.io/) and `make`.

```bash
cp .env.example .env     # fill in DATABASE_URL and NEBIUS_API_KEY
make api                 # http://localhost:8000/docs
make dev-web             # http://localhost:3000
make test && make lint
make api-types           # after changing contracts
```

Database: `make migrate`, then `make seed` and `make ingest` to load the official documents.
The case data pack (official PDFs, cantonal table, sample booklets) belongs to the case and is not
part of this repository: put it in `data/` locally to seed and ingest.

**iPad app**: open `apps/Implace/Implace.xcodeproj` in Xcode and run on an iPad (iPadOS 18+). It talks
to <https://implace.xyz> by default; `-apiBase http://127.0.0.1:8000` points the simulator at a local
API. UI tests:
`TEST_RUNNER_IMPLACE_API=http://127.0.0.1:8000 xcodebuild test -project apps/Implace/Implace.xcodeproj -scheme Implace -destination 'platform=iOS Simulator,name=iPad Pro 11-inch (M4)'`.

**Deploy**: `ssh <server> /opt/implace/deploy/update.sh` rebuilds and restarts every container and
checks health and the live commit — see [docs/deploy-vultr.md](docs/deploy-vultr.md).

## Privacy and safety

- Nothing about the person is stored: no database rows, no logs, no browser storage; "Neue
  Person" or 10 minutes without input clears the screen. Booklet photos stay in memory for the
  request; GPS and device data are stripped before a model sees them.
- Pharmacist sign-in (PBKDF2, signed session cookie, rate-limited); secrets only in the server's
  environment.
- Every decision cites its source; anything the documents do not back never reaches the screen.
- All test data is fictional.

## Team

- **Timur** — rules engine, medical correctness, counter screen and the Implace design system.
- **Pasha** — AI and knowledge base: models, booklet reading, question parsing, RAG, evaluation,
  deploy, iPad app.
- **Oleg** — GSK mentors, cantonal table parser, front-to-back integration, pitch.
