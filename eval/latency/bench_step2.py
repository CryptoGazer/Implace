"""Step 2: latency, token and cost benchmark for the Nebius models (PLAN.md §7.1).

Run from the repo root:
    .venv/bin/python eval/latency/bench_step2.py            # default: 3 runs for the primary models
    .venv/bin/python eval/latency/bench_step2.py --runs 1   # quick check
Needs: openai, pillow. Reads .env; never prints the API key.
Prices come from .cache/nebius_models.json — run services/api/llm/list_models.py first.

Measures:
  A. Booklet B2 (2 spreads) through vision models: per page and pages in parallel,
     resized (<=1500 px) vs full resolution, JSON-schema support, crude accuracy vs golden B2 (PLAN.md §1.5).
  B. Question parsing (3 questions DE/FR/IT) through the fast model (+ one alternative).
  C. RAG answer over 8 real Impfplan chunks: total time, time-to-first-token, quote verification.
  D. Embeddings: query latency, batch latency, whether the `dimensions` parameter works.
Outputs:
  eval/latency/step2_results.md      aggregated numbers only (safe to commit)
  .cache/bench/step2_raw.json        raw model outputs (git-ignored)
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import os
import re
import statistics
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from openai import OpenAI, APIStatusError
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
BOOKLET_PAGES = [ROOT / "data/03_Vaccination_booklets/B2_Rochat_p1-2.jpg",
                 ROOT / "data/03_Vaccination_booklets/B2_Rochat_p3-4.jpg"]
RAG_FIXTURE = Path(__file__).parent / "fixtures/rag_d01_chunks.json"

# Both keys are sent: chat templates ignore kwargs they do not use.
# Verified on DeepSeek V4.1 Flash: either key gives 0 reasoning tokens.
NO_THINKING = {"chat_template_kwargs": {"thinking": False, "enable_thinking": False}}

# Dropped after the first run (2026-12-05): zai-org/GLM-5.3-Flash ignores the no-thinking kwargs
# (1500 reasoning tokens, 0/7 dates); Qwen/Qwen3-30B-A3B-Instruct-2507 is slow (4.6-6.7 s plain JSON,
# 30-150 s with strict json_schema). See FINDINGS below.
VISION_ALTERNATIVES = ["nvidia/Nemotron-3.5-Super-VL"]
FAST_ALTERNATIVES = ["nvidia/Nemotron-3_5-Lightning"]

FINDINGS = [
    "`zai-org/GLM-5.3-Flash` (vision): no-thinking kwargs are ignored -> 1500 reasoning tokens, 11 s, 0/7 dates. Not usable.",
    "`Qwen/Qwen3-30B-A3B-Instruct-2507` (fast text): 4.6-6.7 s with plain JSON (~30 tok/s), 30-152 s with strict json_schema. Replaced by `nvidia/Nemotron-3_5-Lightning`.",
    "`nvidia/Nemotron-3_5-Lightning` (fast text): 0.5-0.9 s, but with a loose prompt it looped (`coverage` x100 until max_tokens) "
    "and invented conditions (pregnancy, immunodeficiency) for a healthy 55-year-old; with the strict prompt it still invented "
    "`immunosuppressive_therapy` in 1 of 6 runs. Safety > 0.5 s: question parsing uses DeepSeek V4.1 Flash too.",
    "Thinking is ON by default for reasoning models; `reasoning_effort=low` does not disable it, `chat_template_kwargs` does (DeepSeek V4.1 Flash, Nemotron).",
]


# ----------------------------------------------------------------------------- setup

def load_env() -> None:
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip())


def load_prices() -> dict[str, tuple[float, float]]:
    """model id -> (USD per input token, USD per output token) from the verbose /v1/models dump."""
    path = ROOT / ".cache/nebius_models.json"
    if not path.exists():
        raise SystemExit("Run services/api/llm/list_models.py first (it caches prices).")
    api = json.loads(path.read_text(encoding="utf-8"))["api"]
    prices = {}
    for m in api.get("data", api):
        p = m.get("pricing") or {}
        prices[m["id"]] = (float(p.get("prompt") or 0), float(p.get("completion") or 0))
    return prices


def image_data_url(path: Path, max_side: int | None) -> str:
    img = Image.open(path).convert("RGB")
    if max_side and max(img.size) > max_side:
        img.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def parse_json(text: str | None):
    if not text:
        return None
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


# ----------------------------------------------------------------------------- one call

class Bench:
    def __init__(self, client: OpenAI, prices: dict):
        self.client = client
        self.prices = prices
        self.raw: list[dict] = []

    def chat(self, tag: str, model: str, messages: list, *, schema: dict | None = None,
             max_tokens: int = 800, stream: bool = False, extra: dict | None = None) -> dict:
        """One chat completion with thinking disabled. Falls back to json_object if json_schema is rejected.
        `extra` is merged into the request body (e.g. reasoning_effort for models without a thinking switch)."""
        kwargs = dict(model=model, messages=messages, temperature=0, max_tokens=max_tokens,
                      extra_body={**NO_THINKING, **(extra or {})})
        modes = []
        if schema:
            modes.append({"type": "json_schema", "json_schema": {"name": tag.split(":")[0], "schema": schema, "strict": True}})
            modes.append({"type": "json_object"})
        modes.append(None)  # last resort: plain text, JSON requested in the prompt only

        for mode in modes:
            call = dict(kwargs)
            if mode:
                call["response_format"] = mode
            t0 = time.perf_counter()
            try:
                if stream:
                    res = self._stream(call, t0)
                else:
                    r = self.client.chat.completions.create(**call)
                    res = {"t": time.perf_counter() - t0, "ttft": None, "content": r.choices[0].message.content,
                           "usage": r.usage.model_dump() if r.usage else {}, "finish": r.choices[0].finish_reason}
            except APIStatusError as e:
                if mode and e.status_code in (400, 422):
                    continue  # this response_format is not supported by the model: try the next one
                res = {"t": time.perf_counter() - t0, "error": f"HTTP {e.status_code}: {str(e)[:200]}"}
                break
            res["json_mode"] = mode["type"] if mode else "prompt-only"
            break

        usage = res.get("usage") or {}
        res["in"] = usage.get("prompt_tokens")
        res["out"] = usage.get("completion_tokens")
        res["reasoning"] = (usage.get("completion_tokens_details") or {}).get("reasoning_tokens")
        pin, pout = self.prices.get(model, (0, 0))
        res["usd"] = (res["in"] or 0) * pin + (res["out"] or 0) * pout
        res["json"] = parse_json(res.get("content"))
        res.update(tag=tag, model=model)
        self.raw.append(res)
        return res

    def _stream(self, call: dict, t0: float) -> dict:
        call = dict(call, stream=True, stream_options={"include_usage": True})
        ttft, parts, usage, finish = None, [], {}, None
        for chunk in self.client.chat.completions.create(**call):
            if chunk.choices:
                delta = chunk.choices[0].delta.content
                if delta:
                    ttft = ttft or time.perf_counter() - t0
                    parts.append(delta)
                finish = chunk.choices[0].finish_reason or finish
            if chunk.usage:
                usage = chunk.usage.model_dump()
        return {"t": time.perf_counter() - t0, "ttft": ttft, "content": "".join(parts), "usage": usage, "finish": finish}


# ----------------------------------------------------------------------------- A. booklet

BOOKLET_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["birth", "entries"],
    "properties": {
        "birth": {"type": ["string", "null"], "description": "Date of birth exactly as written, if visible"},
        "entries": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["sec", "d_raw", "d", "prod", "lot", "src", "note", "conf"],
            "properties": {
                "sec": {"type": "string", "description": "Section heading of the page the row is on"},
                "d_raw": {"type": "string", "description": "Administration date exactly as written"},
                "d": {"type": ["string", "null"], "description": "ISO date YYYY-MM-DD, or YYYY if only a year"},
                "prod": {"type": "string", "description": "Vaccine / product name as written"},
                "lot": {"type": ["string", "null"]},
                "src": {"type": "string", "enum": ["label", "hand"]},
                "note": {"type": ["string", "null"], "description": "Extra marks: dose number, 'recopié', 'lt. Pat.', illegible"},
                "conf": {"type": "number", "description": "0..1 confidence for the date"},
            }}},
    },
}

BOOKLET_PROMPT = (
    "You read one photo (two pages) of a Swiss vaccination booklet (German/French/Italian). "
    "Return JSON only. One entry per filled table row. Copy text exactly as written; do not interpret medically. "
    "IMPORTANT: 'EXP' and 'Lot' on stickers are NOT the administration date; the administration date is in the Date column. "
    "Keep each row's own section heading even if the product does not match the section. "
    "If a date or name is illegible, keep the raw text and lower 'conf'."
)

# Golden B2 (PLAN.md §1.5): administration dates that must be found, and sticker EXP dates that must not.
B2_EXPECTED = ["1977", "1984-05-14", "2004-09-07", "2024-10-21", "2025-11-03", "2025-11-03", "2026-10-15"]
B2_BIRTH = "1959-08-02"
B2_EXP_TRAPS = ("2025-06", "2026-06", "2028-03")


def score_b2(results: list[dict]) -> dict:
    dates, raw_birth, products = [], [], []
    for r in results:
        j = r.get("json") or {}
        raw_birth.append(str(j.get("birth") or ""))
        for e in j.get("entries") or []:
            dates.append(str(e.get("d") or e.get("d_raw") or ""))
            products.append(str(e.get("prod") or ""))
    pool, found = list(dates), 0
    for exp in B2_EXPECTED:
        hit = next((d for d in pool if d.startswith(exp)), None)
        if hit:
            found += 1
            pool.remove(hit)
    birth_ok = any(re.search(r"0?2[./-]0?8[./-](19)?59", b) or B2_BIRTH in b for b in raw_birth)
    exp_leaks = sum(1 for d in dates if d.startswith(B2_EXP_TRAPS))
    covid_found = any("spikevax" in p.lower() for p in products)
    return {"dates_found": f"{found}/{len(B2_EXPECTED)}", "birth": birth_ok, "exp_leaks": exp_leaks,
            "covid_on_flu_page": covid_found, "entries": len(dates)}


def run_booklet(b: Bench, model: str, run: int, max_side: int | None) -> dict:
    def page(path: Path) -> dict:
        msgs = [{"role": "user", "content": [
            {"type": "text", "text": BOOKLET_PROMPT},
            {"type": "image_url", "image_url": {"url": image_data_url(path, max_side)}}]}]
        return b.chat(f"booklet:{path.stem}:run{run}:{max_side or 'full'}", model, msgs,
                      schema=BOOKLET_SCHEMA, max_tokens=1500)

    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=len(BOOKLET_PAGES)) as pool:
        pages = list(pool.map(page, BOOKLET_PAGES))
    wall = time.perf_counter() - t0
    return {"model": model, "run": run, "max_side": max_side or "full", "wall": wall, "pages": pages,
            "score": score_b2(pages)}


# ----------------------------------------------------------------------------- B. question parsing

CANTONS = ["AG", "AI", "AR", "BE", "BL", "BS", "FR", "GE", "GL", "GR", "JU", "LU", "NE",
           "NW", "OW", "SG", "SH", "SO", "SZ", "TG", "TI", "UR", "VD", "VS", "ZG", "ZH"]
VACCINE_IDS = ["influenza", "covid19", "tbe", "zoster", "dtp", "pneumococcal", "men_acwy", "men_b", "rsv"]
PARSE_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["intent", "vaccines", "age", "canton", "conds", "asks", "q_de"],
    "properties": {
        "intent": {"type": "string", "enum": ["decision", "reference", "out_of_scope"]},
        "vaccines": {"type": "array", "maxItems": 9, "items": {"type": "string", "enum": VACCINE_IDS}},
        "age": {"type": ["integer", "null"]},
        "canton": {"type": ["string", "null"], "enum": CANTONS + [None]},
        "conds": {"type": "array", "maxItems": 6, "items": {"type": "string", "enum": [
            "pregnancy", "immunodeficiency", "immunosuppressive_therapy", "chronic_disease", "anaphylaxis", "autoimmune"]}},
        "asks": {"type": "array", "maxItems": 5, "items": {"type": "string", "enum": [
            "indication", "coadministration", "coverage", "pharmacy_permission", "schedule"]}},
        "q_de": {"type": "string", "description": "The question translated to German, for full-text search"},
    },
}
# maxItems above + "never guess" below: without them small models loop or invent patient conditions.
PARSE_PROMPT = (
    "Extract structured facts from a pharmacist's question. Do NOT answer it and do NOT decide anything.\n"
    "Rules:\n"
    "- intent: 'decision' if it is about vaccinating THIS patient (indication, timing, coverage, pharmacy permission); "
    "'reference' for general knowledge questions; 'out_of_scope' otherwise.\n"
    "- conds: ONLY conditions explicitly stated in the question. An immunosuppressive drug (e.g. methotrexate) -> "
    "'immunosuppressive_therapy'. Never guess. Empty list if none are stated.\n"
    "- asks: what the pharmacist asks about, each value at most once.\n"
    "- canton: two-letter code if a canton or Swiss city is named, else null.\n"
    "- q_de: the question in German.\nReturn JSON only.\nQuestion: ")
PARSE_EXPECTED = {
    "de": {"vaccines": {"influenza", "zoster"}, "age": 55, "canton": "ZH", "conds": set()},
    "fr": {"vaccines": {"pneumococcal"}, "age": 70, "canton": "NE", "conds": {"immunosuppressive_therapy"}},
    "it": {"vaccines": {"rsv"}, "age": 80, "canton": "TI", "conds": set()},
}


def parse_correct(res: dict) -> bool:
    """All expected facts match exactly — an invented condition counts as a failure."""
    j = res.get("json") or {}
    exp = PARSE_EXPECTED[res["tag"].split(":")[1]]
    return all((set(j.get(k) or []) == v) if isinstance(v, set) else j.get(k) == v for k, v in exp.items())


QUESTIONS = {
    "de": "Patientin 55 Jahre, möchte heute Grippe- und Gürtelroseimpfung. Geht das zusammen? Wird es bezahlt? Darf ich das in meinem Kanton Zürich machen?",
    "fr": "Patient de 70 ans à Neuchâtel, il veut le vaccin contre le pneumocoque. Il prend du méthotrexate.",
    "it": "Paziente di 80 anni in Ticino, vuole il vaccino contro l'RSV. È coperto dalla cassa malati?",
}


# ----------------------------------------------------------------------------- C. RAG

RAG_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["status", "answer", "claims"],
    "properties": {
        "status": {"type": "string", "enum": ["ANSWERED", "NOT_FOUND"]},
        "answer": {"type": "string"},
        "claims": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["text", "chunk_id", "quote"],
            "properties": {"text": {"type": "string"}, "chunk_id": {"type": "string"},
                           "quote": {"type": "string", "description": "Verbatim substring of the chunk"}}}},
    },
}
RAG_QUESTION = "Kann ich Grippe und Gürtelrose am selben Tag impfen?"


def rag_messages(chunks: list[dict]) -> list:
    context = "\n\n".join(f"[{c['chunk_id']}] {c['text']}" for c in chunks)
    system = ("Answer ONLY from the fragments. Every claim needs a chunk_id and a VERBATIM quote copied from that fragment. "
              "If the fragments do not answer the question, return status NOT_FOUND. Answer in the language of the question. "
              "Return JSON only.")
    return [{"role": "system", "content": system},
            {"role": "user", "content": f"Fragments:\n{context}\n\nQuestion: {RAG_QUESTION}"}]


def verify_quotes(res: dict, chunks: list[dict]) -> str:
    norm = lambda s: re.sub(r"\s+", " ", s).strip().lower()
    by_id = {c["chunk_id"]: norm(c["text"]) for c in chunks}
    claims = (res.get("json") or {}).get("claims") or []
    ok = sum(1 for c in claims if norm(c.get("quote", "")) and norm(c.get("quote", "")) in by_id.get(c.get("chunk_id"), ""))
    return f"{ok}/{len(claims)}"


# ----------------------------------------------------------------------------- D. embeddings

def run_embeddings(client: OpenAI, model: str, chunks: list[dict], runs: int) -> dict:
    out = {}
    times = []
    native = client.embeddings.create(model=model, input=[RAG_QUESTION])
    out["native_dim"] = len(native.data[0].embedding)
    dim = int(os.environ.get("EMBED_DIM", 1024))
    for _ in range(runs + 2):  # timed exactly as production will call it: with dimensions=EMBED_DIM
        t0 = time.perf_counter()
        client.embeddings.create(model=model, input=[RAG_QUESTION], dimensions=dim)
        times.append(time.perf_counter() - t0)
    out["query_t"] = times
    t0 = time.perf_counter()
    rb = client.embeddings.create(model=model, input=[c["text"] for c in chunks])
    out["batch8_t"] = time.perf_counter() - t0
    out["batch8_tokens"] = rb.usage.prompt_tokens if rb.usage else None
    try:
        rd = client.embeddings.create(model=model, input=[RAG_QUESTION], dimensions=1024)
        out["dimensions_param"] = f"accepted, returned {len(rd.data[0].embedding)}"
    except APIStatusError as e:
        out["dimensions_param"] = f"rejected (HTTP {e.status_code}) -> truncate client-side"
    return out


# ----------------------------------------------------------------------------- report

def stats(values: list[float]) -> str:
    values = [v for v in values if v is not None]
    if not values:
        return "—"
    if len(values) == 1:
        return f"{values[0]:.2f}"
    return f"{statistics.median(values):.2f} (max {max(values):.2f})"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=3)
    args = ap.parse_args()

    load_env()
    client = OpenAI(base_url=os.environ["NEBIUS_BASE_URL"], api_key=os.environ["NEBIUS_API_KEY"],
                    timeout=120, max_retries=1)
    b = Bench(client, load_prices())
    vlm, llm, fast, emb = (os.environ[k] for k in ("NEBIUS_VLM_MODEL", "NEBIUS_LLM_MODEL", "NEBIUS_LLM_FAST_MODEL", "EMBED_MODEL"))
    chunks = json.loads(RAG_FIXTURE.read_text(encoding="utf-8"))
    md: list[str] = [f"# Step 2 — Nebius latency & cost ({time.strftime('%Y-%m-%d %H:%M')})", "",
                     "Thinking disabled via `chat_template_kwargs`. Times in seconds: median (max). "
                     f"Primary models: {args.runs} runs; alternatives: 1 run.", "",
                     "## Findings", ""] + [f"- {f}" for f in FINDINGS] + [""]

    # A. booklet
    print("A. booklet ...", flush=True)
    booklet_runs = [run_booklet(b, vlm, i, 1500) for i in range(args.runs)]
    booklet_runs.append(run_booklet(b, vlm, 0, None))
    for alt in VISION_ALTERNATIVES:
        booklet_runs.append(run_booklet(b, alt, 0, 1500))
    md += ["## A. Booklet B2 (2 spreads, pages in parallel)", "",
           "| Model | Image | Wall (both pages) | Per page | In tok/page | Out tok/page | Reasoning tok | JSON mode | $ / booklet | B2 dates | Birth | EXP leaks | COVID on flu page |",
           "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    groups: dict[tuple, list[dict]] = {}
    for r in booklet_runs:
        groups.setdefault((r["model"], r["max_side"]), []).append(r)
    for (model, side), runs in groups.items():
        pages = [p for r in runs for p in r["pages"]]
        errors = [p["error"] for p in pages if p.get("error")]
        if errors:
            md.append(f"| `{model}` | {side} | ERROR: {errors[0][:80]} |||||||||||")
            continue
        last = runs[-1]["score"]
        usd = statistics.mean(sum(p["usd"] for p in r["pages"]) for r in runs)
        md.append(f"| `{model}` | {side} | {stats([r['wall'] for r in runs])} | {stats([p['t'] for p in pages])} | "
                  f"{statistics.mean(p['in'] or 0 for p in pages):.0f} | {statistics.mean(p['out'] or 0 for p in pages):.0f} | "
                  f"{max((p['reasoning'] or 0) for p in pages)} | {pages[0]['json_mode']} | {usd:.4f} | "
                  f"{last['dates_found']} | {'yes' if last['birth'] else 'no'} | {last['exp_leaks']} | "
                  f"{'yes' if last['covid_on_flu_page'] else 'no'} |")

    # B. question parsing
    print("B. question parsing ...", flush=True)
    md += ["", "## B. Question parsing (DE / FR / IT)", "",
           "| Model | Time | In tok | Out tok | Reasoning tok | JSON mode | $ / question | Facts correct | Sample (de) |", "|---|---|---|---|---|---|---|---|---|"]
    for model, runs in [(fast, args.runs)] + [(m, 1) for m in FAST_ALTERNATIVES]:
        res = [b.chat(f"parse:{lang}:run{i}", model, [{"role": "user", "content": PARSE_PROMPT + q}],
                      schema=PARSE_SCHEMA, max_tokens=300)
               for i in range(runs) for lang, q in QUESTIONS.items()]
        if any(r.get("error") for r in res):
            md.append(f"| `{model}` | ERROR: {next(r['error'] for r in res if r.get('error'))[:80]} ||||||||")
            continue
        sample = next((r["json"] for r in res if r["tag"].startswith("parse:de")), None)
        sample_s = json.dumps({k: sample[k] for k in ("intent", "vaccines", "age", "canton", "asks")}, ensure_ascii=False) if sample else "invalid JSON"
        md.append(f"| `{model}` | {stats([r['t'] for r in res])} | {statistics.mean(r['in'] or 0 for r in res):.0f} | "
                  f"{statistics.mean(r['out'] or 0 for r in res):.0f} | {max((r['reasoning'] or 0) for r in res)} | "
                  f"{res[0]['json_mode']} | {statistics.mean(r['usd'] for r in res):.5f} | "
                  f"{sum(parse_correct(r) for r in res)}/{len(res)} | `{sample_s}` |")

    # C. RAG
    print("C. RAG ...", flush=True)
    rag = [b.chat(f"rag:run{i}", llm, rag_messages(chunks), schema=RAG_SCHEMA, max_tokens=700) for i in range(args.runs)]
    rag_stream = b.chat("rag:stream", llm, rag_messages(chunks), max_tokens=700, stream=True)
    md += ["", f"## C. RAG answer (8 Impfplan chunks, question: «{RAG_QUESTION}»)", "",
           "| Model | Time | TTFT (stream) | In tok | Out tok | Reasoning tok | JSON mode | $ / answer | Quotes verified | Status |",
           "|---|---|---|---|---|---|---|---|---|---|"]
    if any(r.get("error") for r in rag):
        md.append(f"| `{llm}` | ERROR: {next(r['error'] for r in rag if r.get('error'))[:80]} |||||||||")
    else:
        md.append(f"| `{llm}` | {stats([r['t'] for r in rag])} | {stats([rag_stream.get('ttft')])} | "
                  f"{statistics.mean(r['in'] or 0 for r in rag):.0f} | {statistics.mean(r['out'] or 0 for r in rag):.0f} | "
                  f"{max((r['reasoning'] or 0) for r in rag)} | {rag[0]['json_mode']} | {statistics.mean(r['usd'] for r in rag):.5f} | "
                  f"{verify_quotes(rag[-1], chunks)} | {(rag[-1].get('json') or {}).get('status')} |")

    # D. embeddings
    print("D. embeddings ...", flush=True)
    e = run_embeddings(client, emb, chunks, args.runs)
    pin, _ = b.prices.get(emb, (0, 0))
    md += ["", "## D. Embeddings", "",
           f"- `{emb}`: native dim **{e['native_dim']}**; `dimensions=1024`: {e['dimensions_param']}",
           f"- Query embedding (dimensions={os.environ.get('EMBED_DIM')}): {stats(e['query_t'])} s",
           f"- Batch of 8 chunks ({e['batch8_tokens']} tokens): {e['batch8_t']:.2f} s, ${(e['batch8_tokens'] or 0) * pin:.6f}"]

    # Per-client cost: booklet (primary, resized) + 2 parses + 1 RAG answer + 1 explanation (~ RAG-sized) + 3 query embeddings
    prim = groups[(vlm, 1500)]
    per_booklet = statistics.mean(sum(p["usd"] for p in r["pages"]) for r in prim)
    parse_usd = statistics.mean(r["usd"] for r in b.raw if r["tag"].startswith("parse:") and r["model"] == fast)
    rag_usd = statistics.mean(r["usd"] for r in rag)
    total = per_booklet + 2 * parse_usd + 2 * rag_usd
    md += ["", "## Cost per client (measured)", "",
           f"Booklet ${per_booklet:.4f} + 2 × question ${parse_usd:.5f} + RAG answer ${rag_usd:.5f} + explanation ≈ ${rag_usd:.5f} "
           f"→ **≈ ${total:.4f} per client** → $100 ≈ {int(100 / total) if total else '∞'} clients."]

    out_md = Path(__file__).parent / "step2_results.md"
    out_md.write_text("\n".join(md) + "\n", encoding="utf-8")
    raw_dir = ROOT / ".cache/bench"
    raw_dir.mkdir(parents=True, exist_ok=True)
    (raw_dir / "step2_raw.json").write_text(json.dumps({"calls": b.raw, "embeddings": e}, ensure_ascii=False, indent=1,
                                                       default=str), encoding="utf-8")
    print("\n".join(md))
    print(f"\nSaved: {out_md}\nRaw:   {raw_dir / 'step2_raw.json'}")


if __name__ == "__main__":
    main()
