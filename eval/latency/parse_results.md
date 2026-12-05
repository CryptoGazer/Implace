# Question parser in production: model + glossary (2026-12-05)

`services/api/llm/questions.py`: Inkling-2-Small (fallback DeepSeek-V4.1-Flash-1017) with the short
prompt, then `services/api/llm/glossary.py`. Every call is scored twice: the model's JSON alone and
after the glossary. Rerun: `services/api/.venv/bin/python eval/latency/eval_parse.py` (~1 min, ~$0.03).
Counter = 17 situations of PLAN 12.2 x 5 languages; cantonal = 60 questions generated from the
cantonal table (`eval/fixtures/parse_cantonal.json`). "Same facts" = intent, vaccines, age, canton
and conditions identical in all 5 languages; "+ topic" also requires the same asked topics.
| Set | Parse | All facts right | de | fr | it | rm | en | Same facts, 5 langs | Same facts + topic | Out-of-list where none asked |
|---|---|---|---|---|---|---|---|---|---|---|
| counter (85) | model only | **88%** (75) | 15/17 | 16/17 | 15/17 | 14/17 | 15/17 | 13/17 | 12/17 | 7 |
| counter (85) | model + glossary | **100%** (85) | 17/17 | 17/17 | 17/17 | 17/17 | 17/17 | 17/17 | 15/17 | 0 |
| cantonal (60) | model only | **97%** (58) | 12/12 | 11/12 | 12/12 | 11/12 | 12/12 | — | — | 2 |
| cantonal (60) | model + glossary | **100%** (60) | 12/12 | 12/12 | 12/12 | 12/12 | 12/12 | — | — | 0 |

Misses after the glossary: none. Out-of-list vaccines reported where none were asked: none.
145 calls: 144 answered by Inkling, 1 by the fallback after the 3 s timeout; 0 errors.
Seconds per question: median 1.01, p95 2.43, max 4.8 (the fallback case).

First run, before "meningococcs ACWY" kept only men_acwy: counter 100%, cantonal 95% (3 misses,
all that one rule).

## Latency: production prompt vs the prompt measured in the model suite

Same 85 counter questions, interleaved, 4 at a time, same model (Inkling), no fallback:

| Prompt | Median s | p95 s | Max s | > 3 s | Prompt tokens | Output tokens |
|---|---|---|---|---|---|---|
| production (+ other_vaccines) | 0.90 | 2.49 | 3.0 | 0 | 282 | 114 |
| suite prompt | 0.86 | 2.42 | 3.6 | 1 | 258 | 104 |

The prompt costs nothing measurable; the endpoint itself was slower than during the suite
(p95 1.1 s then).
