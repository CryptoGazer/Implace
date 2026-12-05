# Extended model benchmark (2026-12-05 02:00)

2 runs per model and dataset; thinking disabled via `chat_template_kwargs` (gpt-oss: `reasoning_effort=low`). Times are seconds, `median / p90`. Latency was measured with all (dataset, model) jobs in parallel, so a model used in 3 datasets got 3 parallel request streams. Re-scored from stored outputs after a golden fix.

## A. Booklets: 12 photos, 5 booklets, 68 rows (pages of one booklet in parallel, image ≤1500 px)

| Model | Dates found | Dates found, code-normalized | Precision | Product ok | Traps | Birth | EXP leaks | Booklet s | $ / booklet | Reasoning tok | Truncated | JSON mode |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `Nemotron-3.5-Super-VL` | 100% (min 100%) | 99% | 100% | 94% | 7/8 | 5/5 | 0 | 2.6 / 3.3 | 0.0028 | 0 | 0 | json_schema |
| `Kimi-K3.1-Pro` | 100% (min 100%) | 100% | 100% | 100% | 8/8 | 5/5 | 0 | 4.4 / 6.1 | 0.0213 | 0 | 0 | json_schema |
| `Qwen3.8-27B` | 97% (min 97%) | 97% | 97% | 95% | 8/8 | 5/5 | 0 | 1.7 / 2.0 | 0.0067 | 0 | 0 | json_schema |
| `DeepSeek-V4.1-Flash-1017-fast` | 97% (min 97%) | 97% | 97% | 100% | 7/8 | 4/5 | 0 | 6.0 / 8.3 | 0.0042 | 0 | 0 | json_schema |
| `DeepSeek-V4.1-Flash-1017` | 96% (min 94%) | 96% | 96% | 100% | 6/8 | 5/5 | 0 | 6.5 / 7.0 | 0.0021 | 0 | 0 | json_schema |
| `Inkling-2-Small` | 96% (min 96%) | 96% | 96% | 100% | 7/8 | 5/5 | 0 | 7.0 / 8.3 | 0.0022 | 0 | 0 | json_schema |
| `MiniMax-M3.1-Flash` | 85% (min 85%) | 85% | 85% | 91% | 5/8 | 4/5 | 0 | 2.3 / 2.5 | 0.0016 | 0 | 0 | json_schema |
| `muse-spark-open` | 68% (min 57%) | 68% | 99% | 100% | 6/8 | 4/5 | 0 | 11.9 / 12.4 | 0.0302 | 2235 | 6 | json_schema |

Trap failures (worst run): `Qwen3.8-27B`: none; `MiniMax-M3.1-Flash`: B2_Rochat_p3-4:covid_on_flu_page:missing, B4_Furrer_p1-2:year_only:missing; `Nemotron-3.5-Super-VL`: B4_Furrer_p3-4:illegible; `DeepSeek-V4.1-Flash-1017-fast`: B4_Furrer_p3-4:illegible; `DeepSeek-V4.1-Flash-1017`: B4_Furrer_p1-2:year_only:missing, B4_Furrer_p3-4:illegible; `Kimi-K3.1-Pro`: none; `muse-spark-open`: B4_Furrer_p1-2:year_only:missing, B4_Furrer_p3-4:illegible:missing; `Inkling-2-Small`: B4_Furrer_p1-2:year_only:missing

## B. Question parsing: 20 questions (DE 6, FR 4, IT 3, RM 3, EN 4)

| Model | All facts correct | Invented conditions | Time s | $ / question | Reasoning tok | Truncated | JSON mode | Most frequent misses |
|---|---|---|---|---|---|---|---|---|
| `gemma-3-27b-it` | 40/40 | 0  | 1.5 / 2.1 | 0.00005 | 0 | 0 | json_schema |  |
| `Inkling-2-Small` | 40/40 | 0  | 1.5 / 2.4 | 0.00018 | 0 | 0 | json_schema |  |
| `DeepSeek-V4.1-Flash-1017-fast` | 40/40 | 0  | 4.2 / 5.8 | 0.00050 | 0 | 0 | json_schema |  |
| `DeepSeek-V4.1-Flash-1017` | 36/40 | 2 ['immuno'] | 1.5 / 1.9 | 0.00016 | 0 | 0 | json_schema | it2:vaccines×2, fr4:conds×2 |
| `gpt-oss-120b` | 34/40 | 0  | 0.9 / 1.2 | 0.00018 | 0 | 0 | json_schema | en1:conds×2, it2:vaccines×2, rm3:canton×1, it3:conds×1 |
| `MiniMax-M3.1-Flash` | 32/40 | 2 ['immuno'] | 0.7 / 0.9 | 0.00012 | 0 | 0 | json_schema | it1:vaccines×2, en2:vaccines×2, fr4:conds×2, it2:vaccines×1 |
| `NVIDIA-Nemotron-3-Nano-30B-A3B` | 22/40 | 2 ['immuno'] | 0.8 / 1.3 | 0.00004 | 0 | 0 | json_schema | rm1:canton×2, rm2:intent+vaccines+conds×2, en1:intent+conds×2, de2:intent+vaccines×2 |
| `Nemotron-3_5-Lightning` | 14/40 | 2 ['immuno'] | 0.5 / 0.6 | 0.00004 | 0 | 0 | json_schema | fr1:age×2, it1:intent+age×2, rm1:intent+canton×2, rm2:intent+age×2 |

## C. RAG: 11 questions (9 answerable, 2 not), top-8 of 14 chunks

Retrieval (`Qwen/Qwen3-Embedding-8B`, dim 1024): gold chunk in top-8 for 11/11 questions (gold rank — de-coadmin: 1, rm-coadmin: 3, de-zoster-okp: 1, de-rsv-okp: 1, de-rsv-who: 1, de-dt-ages: 1, fr-zoster-mtx: 1, it-zoster-doses: 5, en-rsv-preg: 1).

| Model | Status correct | Answered with gold chunk | Answered the unanswerable | Quotes verbatim | Time s | $ / answer | Reasoning tok | Truncated | JSON mode | Failed cases |
|---|---|---|---|---|---|---|---|---|---|---|
| `Kimi-K3.1-Pro` | 22/22 | 18/18 | 0 | 62/62 | 4.3 / 7.3 | 0.01765 | 0 | 0 | json_schema |  |
| `DeepSeek-V4.1-Flash-1017-fast` | 22/22 | 18/18 | 0 | 54/56 | 4.7 / 7.9 | 0.00425 | 0 | 0 | json_schema |  |
| `DeepSeek-V4.1-Flash-1017` | 20/22 | 16/18 | 0 | 42/48 | 4.7 / 11.8 | 0.00207 | 0 | 0 | json_schema | de-rsv-okp |
| `Inkling-2-Small` | 19/22 | 15/18 | 0 | 57/59 | 5.5 / 75.3 | 0.00204 | 0 | 1 | json_schema | it-zoster-doses, rm-coadmin |
| `gpt-oss-120b` | 16/22 | 12/18 | 0 | 12/24 | 0.9 / 1.3 | 0.00091 | 0 | 0 | json_schema | de-coadmin, de-dt-ages, de-rsv-okp, fr-zoster-mtx |
| `Nemotron-3-Ultra-550b-a55b` | 12/22 | 8/18 | 0 | 12/18 | 1.5 / 8.4 | 0.00601 | 0 | 0 | json_schema | de-coadmin, de-dt-ages, de-rsv-okp, de-rsv-who, rm-coadmin |
| `MiniMax-M3` | 4/22 | 0/18 | 0 | 6/6 | 0.8 / 1.4 | 0.00185 | 0 | 0 | json_schema | de-coadmin, de-dt-ages, de-rsv-okp, de-rsv-who, de-zoster-okp, en-rsv-preg, fr-zoster-mtx, it-zoster-doses, rm-coadmin |

## Summary: model × dataset

Cell = main score · median s · $ per unit. Booklets: share of 68 rows with the right date; parse: questions with all facts right; RAG: correct status with gold citation.

| Model | Booklets (68 rows) | Parse (20 q × runs) | RAG (11 q × runs) |
|---|---|---|---|
| `DeepSeek-V4.1-Flash-1017-fast` | 97% · 6.0 s · $0.0042 | 40/40 · 4.2 s · $0.00050 | 22/22 (18/18 gold) · 4.7 s · $0.00425 |
| `DeepSeek-V4.1-Flash-1017` | 96% · 6.5 s · $0.0021 | 36/40 · 1.5 s · $0.00016 | 20/22 (16/18 gold) · 4.7 s · $0.00207 |
| `Nemotron-3.5-Super-VL` | 100% · 2.6 s · $0.0028 | — | — |
| `Qwen3.8-27B` | 97% · 1.7 s · $0.0067 | — | — |
| `Kimi-K3.1-Pro` | 100% · 4.4 s · $0.0213 | — | 22/22 (18/18 gold) · 4.3 s · $0.01765 |
| `Inkling-2-Small` | 96% · 7.0 s · $0.0022 | 40/40 · 1.5 s · $0.00018 | 19/22 (15/18 gold) · 5.5 s · $0.00204 |
| `muse-spark-open` | 68% · 11.9 s · $0.0302 | — | — |
| `MiniMax-M3.1-Flash` | 85% · 2.3 s · $0.0016 | 32/40 · 0.7 s · $0.00012 | — |
| `Nemotron-3_5-Lightning` | — | 14/40 · 0.5 s · $0.00004 | — |
| `NVIDIA-Nemotron-3-Nano-30B-A3B` | — | 22/40 · 0.8 s · $0.00004 | — |
| `gpt-oss-120b` | — | 34/40 · 0.9 s · $0.00018 | 16/22 (12/18 gold) · 0.9 s · $0.00091 |
| `gemma-3-27b-it` | — | 40/40 · 1.5 s · $0.00005 | — |
| `MiniMax-M3` | — | — | 4/22 (0/18 gold) · 0.8 s · $0.00185 |
| `Nemotron-3-Ultra-550b-a55b` | — | — | 12/22 (8/18 gold) · 1.5 s · $0.00601 |
