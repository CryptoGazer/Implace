# Step 2 — Nebius latency & cost (2026-12-05 01:23)

Thinking disabled via `chat_template_kwargs`. Times in seconds: median (max). Primary models: 3 runs; alternatives: 1 run.

## Findings

- `zai-org/GLM-5.3-Flash` (vision): no-thinking kwargs are ignored -> 1500 reasoning tokens, 11 s, 0/7 dates. Not usable.
- `Qwen/Qwen3-30B-A3B-Instruct-2507` (fast text): 4.6-6.7 s with plain JSON (~30 tok/s), 30-152 s with strict json_schema. Replaced by `nvidia/Nemotron-3_5-Lightning`.
- `nvidia/Nemotron-3_5-Lightning` (fast text): 0.5-0.9 s, but with a loose prompt it looped (`coverage` x100 until max_tokens) and invented conditions (pregnancy, immunodeficiency) for a healthy 55-year-old; with the strict prompt it still invented `immunosuppressive_therapy` in 1 of 6 runs. Safety > 0.5 s: question parsing uses DeepSeek V4.1 Flash too.
- Thinking is ON by default for reasoning models; `reasoning_effort=low` does not disable it, `chat_template_kwargs` does (DeepSeek V4.1 Flash, Nemotron).

## A. Booklet B2 (2 spreads, pages in parallel)

| Model | Image | Wall (both pages) | Per page | In tok/page | Out tok/page | Reasoning tok | JSON mode | $ / booklet | B2 dates | Birth | EXP leaks | COVID on flu page |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `deepseek-ai/DeepSeek-V4.1-Flash-1017-fast` | 1500 | 2.33 (max 2.87) | 2.00 (max 2.81) | 1385 | 252 | 0 | json_schema | 0.0029 | 7/7 | yes | 0 | yes |
| `deepseek-ai/DeepSeek-V4.1-Flash-1017-fast` | full | 2.53 | 1.79 (max 2.49) | 1348 | 259 | 0 | json_schema | 0.0029 | 7/7 | yes | 0 | yes |
| `nvidia/Nemotron-3.5-Super-VL` | 1500 | 19.35 | 17.34 (max 19.29) | 1772 | 496 | 0 | json_schema | 0.0020 | 5/7 | yes | 0 | yes |

## B. Question parsing (DE / FR / IT)

| Model | Time | In tok | Out tok | Reasoning tok | JSON mode | $ / question | Facts correct | Sample (de) |
|---|---|---|---|---|---|---|---|---|
| `deepseek-ai/DeepSeek-V4.1-Flash-1017-fast` | 0.84 (max 1.76) | 521 | 81 | 0 | json_schema | 0.00051 | 9/9 | `{"intent": "decision", "vaccines": ["influenza", "zoster"], "age": 55, "canton": "ZH", "asks": ["coadministration", "coverage", "pharmacy_permission"]}` |
| `nvidia/Nemotron-3_5-Lightning` | 0.53 (max 0.61) | 208 | 93 | 0 | json_schema | 0.00003 | 3/3 | `{"intent": "decision", "vaccines": ["influenza", "zoster"], "age": 55, "canton": "ZH", "asks": ["coadministration", "coverage", "pharmacy_permission"]}` |

## C. RAG answer (8 Impfplan chunks, question: «Kann ich Grippe und Gürtelrose am selben Tag impfen?»)

| Model | Time | TTFT (stream) | In tok | Out tok | Reasoning tok | JSON mode | $ / answer | Quotes verified | Status |
|---|---|---|---|---|---|---|---|---|---|
| `deepseek-ai/DeepSeek-V4.1-Flash-1017-fast` | 1.23 (max 1.92) | 0.52 | 6178 | 263 | 0 | json_schema | 0.00434 | 2/2 | ANSWERED |

## D. Embeddings

- `Qwen/Qwen3-Embedding-8B`: native dim **4096**; `dimensions=1024`: accepted, returned 1024
- Query embedding (dimensions=1024): 1.15 (max 2.53) s
- Batch of 8 chunks (6316 tokens): 2.39 s, $0.000063

## Cost per client (measured)

Booklet $0.0029 + 2 × question $0.00051 + RAG answer $0.00434 + explanation ≈ $0.00434 → **≈ $0.0126 per client** → $100 ≈ 7962 clients.
