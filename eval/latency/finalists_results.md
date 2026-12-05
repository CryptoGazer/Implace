# Extended model benchmark (2026-12-05 02:08)

3 runs per model and dataset; thinking disabled via `chat_template_kwargs` (gpt-oss: `reasoning_effort=low`). Times are seconds, `median / p90`. Wall time of the whole benchmark: 420 s.

## A. Booklets: 12 photos, 5 booklets, 68 rows (pages of one booklet in parallel, image ≤1500 px)

| Model | Dates found | Dates found, code-normalized | Precision | Product ok | Traps | Birth | EXP leaks | Booklet s | $ / booklet | Reasoning tok | Truncated | JSON mode |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `Nemotron-3.5-Super-VL` | 100% (min 100%) | 99% | 100% | 94% | 7/8 | 5/5 | 0 | 2.7 / 3.1 | 0.0028 | 0 | 0 | json_schema |
| `Kimi-K3.1-Pro` ⚠ 1/36 errors: HTTP 529: Error code: 529 - System is overloaded | 100% (min 94%) | 100% | 100% | 100% | 8/8 | 5/5 | 0 | 9.2 / 17.0 | 0.0208 | 0 | 0 | error, json_schema |
| `Qwen3.8-27B` | 97% (min 97%) | 97% | 97% | 98% | 8/8 | 5/5 | 0 | 1.8 / 2.4 | 0.0067 | 0 | 0 | json_schema |
| `DeepSeek-V4.1-Flash-1017-fast` | 97% (min 97%) | 97% | 97% | 100% | 7/8 | 4/5 | 0 | 7.5 / 15.4 | 0.0042 | 0 | 0 | json_schema |

Trap failures (worst run): `Qwen3.8-27B`: none; `Nemotron-3.5-Super-VL`: B4_Furrer_p3-4:illegible; `DeepSeek-V4.1-Flash-1017-fast`: B4_Furrer_p3-4:illegible; `Kimi-K3.1-Pro`: B2_Rochat_p3-4:covid_on_flu_page:missing

## B. Question parsing: 20 questions (DE 6, FR 4, IT 3, RM 3, EN 4)

| Model | All facts correct | Invented conditions | Time s | $ / question | Reasoning tok | Truncated | JSON mode | Most frequent misses |
|---|---|---|---|---|---|---|---|---|
| `DeepSeek-V4.1-Flash-1017-fast` | 60/60 | 0  | 0.6 / 5.4 | 0.00050 | 0 | 0 | json_schema |  |
| `gemma-3-27b-it` | 60/60 | 0  | 6.5 / 9.7 | 0.00005 | 0 | 0 | json_schema |  |

## C. RAG: 11 questions (9 answerable, 2 not), top-8 of 14 chunks

Retrieval (`Qwen/Qwen3-Embedding-8B`, dim 1024): gold chunk in top-8 for 11/11 questions (gold rank — de-coadmin: 1, rm-coadmin: 3, de-zoster-okp: 1, de-rsv-okp: 1, de-rsv-who: 1, de-dt-ages: 1, fr-zoster-mtx: 1, it-zoster-doses: 5, en-rsv-preg: 1).

| Model | Status correct | Answered with gold chunk | Answered the unanswerable | Quotes verbatim | Time s | $ / answer | Reasoning tok | Truncated | JSON mode | Failed cases |
|---|---|---|---|---|---|---|---|---|---|---|
| `Kimi-K3.1-Pro` | 33/33 | 27/27 | 0 | 99/99 | 6.5 / 9.6 | 0.01781 | 0 | 0 | json_schema |  |
| `DeepSeek-V4.1-Flash-1017-fast` | 33/33 | 27/27 | 0 | 79/82 | 0.9 / 1.5 | 0.00422 | 0 | 0 | json_schema |  |

## Summary: model × dataset

Cell = main score · median s · $ per unit. Booklets: share of 68 rows with the right date; parse: questions with all facts right; RAG: correct status with gold citation.

| Model | Booklets (68 rows) | Parse (20 q × runs) | RAG (11 q × runs) |
|---|---|---|---|
| `DeepSeek-V4.1-Flash-1017-fast` | 97% · 7.5 s · $0.0042 | 60/60 · 0.6 s · $0.00050 | 33/33 (27/27 gold) · 0.9 s · $0.00422 |
| `Nemotron-3.5-Super-VL` | 100% · 2.7 s · $0.0028 | — | — |
| `Qwen3.8-27B` | 97% · 1.8 s · $0.0067 | — | — |
| `Kimi-K3.1-Pro` | 100% · 9.2 s · $0.0208 | — | 33/33 (27/27 gold) · 6.5 s · $0.01781 |
| `gemma-3-27b-it` | — | 60/60 · 6.5 s · $0.00005 | — |
