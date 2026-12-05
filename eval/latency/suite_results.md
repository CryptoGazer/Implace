# Model test suite (2026-12-05 09:21)

One run per item; thinking disabled; parse and RAG calls with up to 4 in flight per model. Times in seconds (median / p95). Overloaded (HTTP 529/5xx) calls are retried twice; times include the retries. Wall time 1268 s, spend $3.23.

## A. Booklets under real-world photo conditions (12 photos, 68 rows per condition)

| Model | orig | small | rotated | blurry | dark | Mean | Worst | Traps (orig) | Birth (all) | EXP leaks | Booklet s | $ / booklet |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `Kimi-K3.1-Pro` | 100% | 96% | 97% | 74% | 100% | **93%** | 74% | 8/8 | 23/25 | 0 | 2.8 / 3.8 | 0.0205 |
| `Qwen3.8-27B` | 97% | 91% | 91% | 75% | 96% | **90%** | 75% | 8/8 | 24/25 | 0 | 1.7 / 2.1 | 0.0067 |
| `Nemotron-3.5-Super-VL` | 100% | 78% | 91% | 68% | 97% | **87%** | 68% | 7/8 | 22/25 | 0 | 2.7 / 3.2 | 0.0027 |
| `DeepSeek-V4.1-Flash-1017-fast` | 94% | 82% | 94% | 66% | 97% | **87%** | 66% | 7/8 | 23/25 | 0 | 16.4 / 32.6 | 0.0041 |

## B. Question parsing

Counter = 17 situations of PLAN 12.2 × 5 languages (85). Invariant = situations answered in all 5 languages with an identical parse (intent, vaccines, age, canton, conditions, asks); a failed call breaks it. Cantonal = 60 questions generated from the cantonal table (small towns, vaccine wording per language).

| Model | Counter all facts | DE | FR | IT | RM | EN | Invariant | Cantonal all facts | Invented conditions | s | $ / question | Most missed fields |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `DeepSeek-V4.1-Flash-1017-fast` ⚠ 1 errors | **95%** | 94% | 100% | 94% | 94% | 94% | 9/17 | **98%** | 0  | 8.2 / 25.9 | 0.00051 | age×5, asks×1, canton×1 |
| `Inkling-2-Small` | **88%** | 88% | 88% | 88% | 88% | 88% | 15/17 | **100%** | 0  | 0.8 / 1.1 | 0.00018 | age×5, vaccines×5 |
| `DeepSeek-V4.1-Flash-1017` | **82%** | 82% | 82% | 82% | 82% | 82% | 10/17 | **97%** | 0  | 0.8 / 1.3 | 0.00016 | vaccines×10, age×5, canton×2 |
| `gemma-3-27b-it` | **82%** | 88% | 82% | 82% | 71% | 88% | 7/17 | **97%** | 0  | 2.8 / 5.8 | 0.00005 | vaccines×9, age×5, canton×3 |
| `Nemotron-3.5-Super-VL` | **73%** | 76% | 82% | 76% | 53% | 76% | 6/17 | **100%** | 0  | 0.5 / 0.8 | 0.00015 | vaccines×10, conds×5, age×4 |
| `Qwen3.8-27B` | **82%** | 82% | 76% | 88% | 88% | 76% | 10/17 | **77%** | 0  | 0.4 / 0.7 | 0.00045 | canton×16, vaccines×8, age×5 |
| `MiniMax-M3.1-Flash` | **75%** | 82% | 71% | 71% | 76% | 76% | 2/17 | **78%** | 0  | 0.7 / 1.5 | 0.00012 | vaccines×25, canton×7, age×5 |
| `gpt-oss-120b` | **64%** | 71% | 59% | 71% | 47% | 71% | 3/17 | **75%** | 0  | 0.8 / 1.1 | 0.00018 | vaccines×23, age×14, canton×5 |

## C. Retrieval over the full knowledge base (139 chunks of 5 PDFs)

Embedding `Qwen/Qwen3-Embedding-8B` (dim 1024); gold = the chunk the answer is in. RRF = both rankings fused.

| Query | Hand (9) @1 | @3 | @8 | Generated @1 | @3 | @8 |
|---|---|---|---|---|---|---|
| Question as asked | 67% | 78% | 100% | 50% | 70% | 90% |
| German translation (q_de) | 78% | 78% | 100% | 50% | 70% | 93% |
| Both (RRF) | 67% | 78% | 100% | 50% | 73% | 90% |

## D. RAG answers (top-8 by RRF; hand 11 incl. 2 unanswerable, generated 30, unanswerable +6)

| Model | Hand: right + gold quoted | Generated: right + gold quoted | Generated: answered | Unanswerable → NOT_FOUND | Invented answers | Quotes verbatim | s | $ / answer |
|---|---|---|---|---|---|---|---|---|
| `DeepSeek-V4.1-Flash-1017-fast` | 10/11 | **23/30** | 28/30 | 6/6 | 0 | 95% | 8.4 / 19.5 | 0.00437 |
| `Kimi-K3.1-Pro` | 10/11 | **23/30** | 28/30 | 5/6 | 1 | 99% | 2.3 / 5.4 | 0.01727 |
| `DeepSeek-V4.1-Flash-1017` | 10/11 | **19/30** | 22/30 | 6/6 | 0 | 93% | 1.3 / 4.0 | 0.00212 |
| `Inkling-2-Small` | 6/11 | **19/30** | 20/30 | 6/6 | 0 | 98% | 2.1 / 7.6 | 0.00207 |
| `Qwen3.8-27B` | 6/11 | **12/30** | 17/30 | 6/6 | 0 | 76% | 0.8 / 1.3 | 0.00329 |
| `gpt-oss-120b` | 3/11 | **2/30** | 8/30 | 5/6 | 0 | 47% | 0.8 / 2.0 | 0.00102 |
| `Nemotron-3.5-Super-VL` | 2/11 | **0/30** | 0/30 | 6/6 | 0 | 100% | 0.7 / 1.2 | 0.00194 |

## E. End to end: 20 clients, 5 at a time, booklet + 2 questions + 1 RAG answer (configs measured one after another; one model name = booklet by Nemotron, text by this model)

| Booklet / parse / RAG model | Booklet s (med / p95) | 2 questions s | RAG s | Total s (med / p95 / max) | ≤ 30 s | Errors | $ / client |
|---|---|---|---|---|---|---|---|
| `DeepSeek-V4.1-Flash-1017-fast` | 3.3 / 4.3 | 16.0 | 10.6 | 33.1 / 49.7 / 57.1 | **8/20** | 0 | 0.0085 |
| `DeepSeek-V4.1-Flash-1017` | 3.5 / 8.5 | 1.9 | 2.6 | 8.2 / 11.5 / 12.4 | **20/20** | 0 | 0.0054 |
| `Qwen3.8-27B` | 3.6 / 4.4 | 1.0 | 1.2 | 5.6 / 7.8 / 9.0 | **20/20** | 0 | 0.0073 |
| `Qwen3.8-27B` / `Inkling-2-Small` / `DeepSeek-V4.1-Flash-1017` | 2.0 / 2.9 | 2.0 | 1.9 | 5.6 / 10.5 / 128.1 | **19/20** | 0 | 0.0092 |

## Summary: every model × every dataset

Booklets = share of 68 rows with the right date (original photos / mean over 5 conditions). Counter = 85 questions (17 situations × 5 languages); Lang = situations parsed identically in all languages; Cantonal = 60 generated questions; RAG = right status and the gold chunk cited with a verbatim quote (hand + generated), NF = unanswerable questions correctly refused.

| Model | Booklets orig | Booklets mean | Booklet s | Counter | Lang | Cantonal | Invented cond. | Parse s | RAG right+gold | NF | Quotes | RAG s | Overloaded (529) / calls | $ booklet / question / answer |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `Nemotron-3.5-Super-VL` | 100% | 87% | 2.7 | 73% | 6/17 | 100% | 0 | 0.5 | 5% | 6/6 | 100% | 0.7 | 0/252 | 0.0027 / 0.00015 / 0.0019 |
| `Qwen3.8-27B` | 97% | 90% | 1.7 | 82% | 10/17 | 77% | 0 | 0.4 | 44% | 6/6 | 76% | 0.8 | 0/252 | 0.0067 / 0.00045 / 0.0033 |
| `DeepSeek-V4.1-Flash-1017-fast` | 94% | 87% | 16.4 | 95% | 9/17 | 98% | 0 | 8.2 | 80% | 6/6 | 95% | 8.4 | 33/284 | 0.0041 / 0.00051 / 0.0044 |
| `Kimi-K3.1-Pro` | 100% | 93% | 2.8 | — | — | — | — | — | 80% | 5/6 | 99% | 2.3 | 0/107 | 0.0205 / — / 0.0173 |
| `DeepSeek-V4.1-Flash-1017` | — | — | — | 82% | 10/17 | 97% | 0 | 0.8 | 71% | 6/6 | 93% | 1.3 | 0/192 | — / 0.00016 / 0.0021 |
| `gemma-3-27b-it` | — | — | — | 82% | 7/17 | 97% | 0 | 2.8 | — | — | — | — | 0/145 | — / 0.00005 / — |
| `gpt-oss-120b` | — | — | — | 64% | 3/17 | 75% | 0 | 0.8 | 12% | 5/6 | 47% | 0.8 | 0/192 | — / 0.00018 / 0.0010 |
| `Inkling-2-Small` | — | — | — | 88% | 15/17 | 100% | 0 | 0.8 | 61% | 6/6 | 98% | 2.1 | 0/192 | — / 0.00018 / 0.0021 |
| `MiniMax-M3.1-Flash` | — | — | — | 75% | 2/17 | 78% | 0 | 0.7 | — | — | — | — | 0/145 | — / 0.00012 / — |
