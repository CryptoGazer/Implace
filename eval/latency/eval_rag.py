"""RAG eval over the live knowledge base (PLAN 5.2 step 9): retrieval, verified quotes, refusals.

    services/api/.venv/bin/python eval/latency/eval_rag.py              # 47 questions, ~$0.3
    services/api/.venv/bin/python eval/latency/eval_rag.py --runs 2     # p95 over more calls, ~$0.6
    services/api/.venv/bin/python eval/latency/eval_rag.py --rescore    # report from the raw file
    services/api/.venv/bin/python eval/latency/eval_rag.py --langs de,fr,it,en  # same questions per language

Needs NEBIUS_API_KEY and DATABASE_URL (root .env) and `make ingest` done. Every question goes the
production path: parse_question (q_de, vaccines, intent) -> embeddings -> hybrid SQL -> RAG model
-> verbatim check (llm/rag.py). Retrieval is also run with the query instruction, without
the vaccine boost, with equal weights and with full text alone (embeddings down).

Scores (questions: eval/fixtures/rag_questions.json, gold = document + PDF page):
- recall@k: a chunk of a gold page among the first k passages;
- correct: answerable -> kind "rag" with a verified citation on a gold page;
           unanswerable -> kind "unknown" (the UI says "not in the documents, check ...");
- verified: claims whose quote is verbatim in a given passage / all claims the model made.
Writes eval/latency/rag_results.md; raw rows in .cache/bench/rag_raw.json (never committed).
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "services/api"))
sys.path.insert(0, str(Path(__file__).parent))

import psycopg  # noqa: E402

from app.settings import get_settings  # noqa: E402
from contracts import Lang, seams  # noqa: E402
from contracts.enums import Intent  # noqa: E402
from eval_booklet import cache_dir, prices  # noqa: E402
from kb import search, store  # noqa: E402
from llm import client, questions, rag  # noqa: E402

TODAY = date(2026, 12, 5)
QUESTIONS_FILE = ROOT / "eval/fixtures/rag_questions.json"
QUESTIONS = json.loads(QUESTIONS_FILE.read_text("utf-8"))["questions"]
REPORT = Path(__file__).parent / "rag_results.md"
RAW = cache_dir() / "bench/rag_raw.json"
SNAPSHOT: str | None = None  # --snapshot: evaluate a candidate before it is activated
DEEP = 20  # passages ranked for recall@k; the RAG model gets search.TOP_K of them
VARIANTS = {  # name: (query instruction, weights; None = no vectors, as when embeddings fail)
    "chosen": (False, search.WEIGHTS),
    "equal_weights": (False, search.Weights(1.0, 1.0, 1.0, 1.0)),
    "with_instruction": (True, search.WEIGHTS),
    "embeddings_only": (False, search.Weights(1.0, 1.0, 0.0, 0.0)),
    "fulltext_only": (False, None),
}

_local = threading.local()
_real_chat = client.chat_json


def _traced_chat(role, messages, schema, max_tokens=800):  # noqa: ANN001, ANN202
    t0 = time.perf_counter()
    try:
        res = _real_chat(role, messages, schema, max_tokens)
    except client.LLMUnavailable as e:
        _local.calls.append({"role": role, "error": str(e), "t": time.perf_counter() - t0})
        raise
    _local.calls.append(
        {"role": role, "model": res.model, "fallback": res.fallback_used, "t": res.seconds,
         "usage": res.usage}
    )  # fmt: skip
    return res


# Every model call of the pipeline is recorded per question (the parser imports chat_json).
client.chat_json = _traced_chat
questions.chat_json = _traced_chat


def route(parsed) -> str:  # noqa: ANN001
    """Where /api/ask would send the question: `plan` in app/routes/ask.py (timur bd06aee):
    every decision also gets the documents' answer."""
    if parsed.intent == Intent.OUT_OF_SCOPE:
        return "out_of_scope"
    if parsed.other_vaccines and not parsed.vaccines:
        return "not_in_sources"
    if parsed.intent == Intent.REFERENCE:
        return "rag"
    return "engine+rag"  # timur bd06aee: every decision also gets the documents' answer


def edition(doc: str) -> str:
    """D01-FR / D01-IT (French, Italian editions) and D01T, D05T (their tables, transcribed) are
    pages of D01 and D05: the same gold."""
    base = doc.split("-")[0]
    return base[:-1] if base.endswith("T") else base


def gold_rank(q: dict, hits: list) -> int | None:
    gold = {(d, p) for d, p in q["gold"]}
    return next((i for i, h in enumerate(hits, 1) if (edition(h.doc), h.page) in gold), None)


def one(q: dict, run: int) -> dict:
    _local.calls = []
    row: dict = {"id": q["id"], "set": q["set"], "lang": q["lang"], "status": q["status"],
                 "run": run}  # fmt: skip
    t0 = time.perf_counter()
    try:
        parsed = seams.parse_question(q["q"], Lang(q["lang"]))
    except client.LLMUnavailable as e:
        return row | {"error": f"parse: {e}", "calls": _local.calls}
    t1 = time.perf_counter()
    row.update(q_de=parsed.q_de, vaccines=[str(v) for v in parsed.vaccines], route=route(parsed))
    vaccines = [str(v) for v in parsed.vaccines]
    asks = [str(a) for a in parsed.asks]
    ranks, top, vectors, embed_s = {}, [], {}, 0.0
    for name, (instruct, weights) in VARIANTS.items():
        if weights is not None and instruct not in vectors:
            s0 = time.perf_counter()
            vectors[instruct] = search.embed_queries(q["q"], parsed.q_de, instruct=instruct)
            if not instruct:  # the production call
                embed_s = time.perf_counter() - s0
        s1 = time.perf_counter()
        hits = store.run(
            lambda conn, v=(vectors[instruct] if weights else None), w=weights: search.search(
                conn, parsed.q_de or q["q"], TODAY, vaccines, v, k=DEEP, weights=w,
                snapshot=SNAPSHOT, lang=q["lang"], asks=asks,
            )
        )
        if name == "chosen":
            sql_s = time.perf_counter() - s1
            # The production path (contracts/seams.py search_kb with the question's language):
            # one edition per page, the question's own; the topic's section ranked (asks).
            top = store.run(
                lambda conn, v=vectors[instruct]: search.search(
                    conn, parsed.q_de or q["q"], TODAY, vaccines, v,
                    snapshot=SNAPSHOT, lang=q["lang"], asks=asks,
                )
            )
        ranks[name] = gold_rank(q, hits)
    row.update(ranks=ranks, embed_s=embed_s, sql_s=sql_s, embed_failed=vectors.get(False) is None)
    t2 = time.perf_counter()
    try:
        res = rag.run(q["q"], Lang(q["lang"]), top) if top else rag.Run([], 0, False)
    except client.LLMUnavailable as e:
        return row | {"error": f"rag: {e}", "calls": _local.calls}
    t3 = time.perf_counter()
    result = rag.build_result(res.verified, "eval")
    gold = {(d, p) for d, p in q["gold"]}
    on_gold = any((edition(c.doc), c.page) in gold for c in result.citations)
    correct = (result.kind == "rag" and on_gold) if q["status"] == "ANSWERED" else result.kind == "unknown"
    return row | {
        "kind": result.kind,
        "second_reading": res.second_reading,
        "answer": result.answer,
        "citations": [{"id": c.id, "quote": c.quote} for c in result.citations],
        "proposed": res.proposed,
        "verified": len(res.verified),
        "on_gold": on_gold,
        "correct": correct,
        "t_parse": t1 - t0,
        "t_rag": t3 - t2,
        "calls": _local.calls,
    }


def pct(a: int, n: int) -> str:
    return f"{a / n:.0%}" if n else "—"


def p95(xs: list[float]) -> float:
    xs = sorted(xs)
    return xs[min(len(xs) - 1, round(0.95 * (len(xs) - 1)))] if xs else 0.0


def usd(call: dict, price: dict) -> float:
    pin, pout = price.get(call.get("model") or "", (0.0, 0.0))
    u = call.get("usage") or {}
    return (u.get("prompt_tokens") or 0) * pin + (u.get("completion_tokens") or 0) * pout


def report(rows: list[dict], wall: float) -> list[str]:
    price = prices()
    ok = [r for r in rows if not r.get("error")]
    ans = [r for r in ok if r["status"] == "ANSWERED"]
    nf = [r for r in ok if r["status"] == "NOT_FOUND"]
    out = [
        "# RAG over the knowledge base: eval",
        "",
        f"Generated by `eval/latency/eval_rag.py` on {date.today():%d.%m.%Y}: {len(rows)} runs of "
        f"{len({r['id'] for r in rows})} questions (eval/fixtures/rag_questions.json), knowledge "
        f"snapshot {SNAPSHOT or store.cached_active_snapshot()}, as of {TODAY:%d.%m.%Y}. Errors: "
        f"{len(rows) - len(ok)}. Wall time {wall:.0f} s.",
        "",
        "## Retrieval (gold = document page)",
        "",
        "| Variant | recall@1 | recall@5 | recall@8 (what RAG gets) | recall@20 |",
        "|---|---|---|---|---|",
    ]
    for name in VARIANTS:
        rk = [r["ranks"][name] for r in ans]
        cells = [pct(sum(1 for x in rk if x and x <= k), len(rk)) for k in (1, 5, 8, 20)]
        out.append(f"| {name} | " + " | ".join(cells) + " |")
    out += ["", "Per set, chosen recall@8:", ""]
    for s in ("hand", "generated"):
        rk = [r["ranks"]["chosen"] for r in ans if r["set"] == s]
        out.append(f"- {s}: {pct(sum(1 for x in rk if x and x <= 8), len(rk))} of {len(rk)}")
    claims = sum(r["proposed"] for r in ok)
    verified = sum(r["verified"] for r in ok)
    out += [
        "",
        "## Answers",
        "",
        "| Measure | Result |",
        "|---|---|",
        f"| Answerable: answered with a verified quote on the gold page | "
        f"{sum(r['correct'] for r in ans)}/{len(ans)} ({pct(sum(r['correct'] for r in ans), len(ans))}) |",
        f"| Answerable: answered, quote on another page | "
        f"{sum(r['kind'] == 'rag' and not r['on_gold'] for r in ans)} |",
        f"| Answerable: \"not in the documents\" | {sum(r['kind'] == 'unknown' for r in ans)} |",
        f"| Unanswerable: \"not in the documents\" (correct refusal) | "
        f"{sum(r['correct'] for r in nf)}/{len(nf)} |",
        f"| Unanswerable: answered anyway | {sum(r['kind'] == 'rag' for r in nf)} |",
        f"| Claims with a verbatim quote / all claims | {verified}/{claims} ({pct(verified, claims)}) |",
        f"| Fallback model used | {sum(any(c.get('fallback') for c in r['calls']) for r in ok)} |",
        f"| Query embedding failed (full text only) | {sum(r['embed_failed'] for r in ok)} |",
        f"| Second reading by the review model (RAG model found nothing) | "
        f"{sum(r['second_reading'] for r in ok)} |",
        "",
        "By language (questions with an answer: quote on the gold page / verified quote on any "
        "page / \"not in the documents\"; questions without: correct refusals):",
        "",
        "| Lang | Gold page | Any page | Not in the documents | Refused (unanswerable) |",
        "|---|---|---|---|---|",
    ]
    for lang in sorted({r["lang"] for r in ok}, key=["de", "fr", "it", "en", "rm"].index):
        sub = [r for r in ans if r["lang"] == lang]
        nfl = [r for r in nf if r["lang"] == lang]
        gold = sum(r["correct"] for r in sub)
        anyp = sum(r["kind"] == "rag" for r in sub)
        out.append(
            f"| {lang} | {gold}/{len(sub)} ({pct(gold, len(sub))}) | {anyp}/{len(sub)} "
            f"({pct(anyp, len(sub))}) | {sum(r['kind'] == 'unknown' for r in sub)} | "
            f"{sum(r['correct'] for r in nfl)}/{len(nfl)} |"
        )
    routes: dict[str, int] = {}
    for r in ok:
        where = r["route"]
        if where in ("engine", "engine+rag"):  # rows stored before e921f34 used the old rule
            where = "engine+rag" if len(r["vaccines"]) >= 2 else "engine"
        routes[where] = routes.get(where, 0) + 1
    out += [
        "",
        "Where /api/ask would send them (parser intent): "
        + ", ".join(f"{k} {v}" for k, v in sorted(routes.items()))
        + ". Every question was answered by RAG here, whatever the route.",
        "",
        "## Time and cost",
        "",
        "| Step | median s | p95 s |",
        "|---|---|---|",
    ]
    steps = {
        "parse (question -> q_de, vaccines)": [r["t_parse"] for r in ok],
        "query embedding": [r["embed_s"] for r in ok],
        "hybrid SQL": [r["sql_s"] for r in ok],
        "RAG model + check": [r["t_rag"] for r in ok],
        "total": [r["t_parse"] + r["embed_s"] + r["sql_s"] + r["t_rag"] for r in ok],
    }
    for name, xs in steps.items():
        out.append(f"| {name} | {statistics.median(xs):.2f} | {p95(xs):.2f} |")
    cost = [sum(usd(c, price) for c in r["calls"]) for r in ok]
    out += [
        "",
        f"Cost per question (parse + RAG): ${statistics.mean(cost):.4f}; this run ${sum(cost):.2f}.",
        "",
        "## Misses",
        "",
        "| Question | Set | Lang | Rank of gold (chosen) | Result |",
        "|---|---|---|---|---|",
    ]
    for r in sorted(ok, key=lambda r: r["id"]):
        if r["correct"]:
            continue
        got = r["kind"] if r["kind"] == "unknown" else ", ".join(c["id"] for c in r["citations"])
        out.append(f"| {r['id']} | {r['set']} | {r['lang']} | {r['ranks']['chosen'] or '>20'} | {got} |")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--parallel", type=int, default=4)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--rescore", action="store_true")
    ap.add_argument("--langs", help="e.g. de,fr,it,en: every question in each of these languages")
    ap.add_argument("--snapshot", help="a candidate snapshot id (default: the active one)")
    ap.add_argument("--tag", help="suffix for the report and raw file, e.g. an A/B config name")
    ap.add_argument("--questions", type=Path, help="another question file, e.g. the tables set")
    args = ap.parse_args()
    global QUESTIONS
    if args.questions:
        QUESTIONS = json.loads(args.questions.read_text("utf-8"))["questions"]
    global SNAPSHOT
    SNAPSHOT = args.snapshot
    report_path, raw_path = REPORT, RAW
    if args.langs:
        report_path = REPORT.with_name("rag_results_langs.md")
        raw_path = RAW.with_name("rag_langs_raw.json")
    if args.tag:
        report_path = report_path.with_name(report_path.stem + f"_{args.tag}.md")
        raw_path = raw_path.with_name(raw_path.stem + f"_{args.tag}.json")
    if args.snapshot:  # a candidate's numbers never overwrite the published report
        report_path = report_path.with_name(report_path.stem + f"_{args.snapshot}.md")
        raw_path = raw_path.with_name(raw_path.stem + f"_{args.snapshot}.json")
    if args.rescore:
        raw = json.loads(raw_path.read_text("utf-8"))
        report_path.write_text("\n".join(report(raw["rows"], raw["wall"])) + "\n", "utf-8")
        return 0
    if not client.live() or not get_settings().database_url:
        print("NEBIUS_API_KEY and DATABASE_URL are needed (root .env)", file=sys.stderr)
        return 1
    # The API tags chunks in the background on its first search; the eval waits for it, so that
    # every question is searched as on a warm server.
    search.vaccine_tags(SNAPSHOT, wait=True)
    with psycopg.connect(get_settings().database_url) as conn:
        absent = ["öffnungszeit", "lugano", "dengue", "qdenga", "cholera", "dukoral", "typhus"]
        found = [w for w in absent if conn.execute(
            "SELECT 1 FROM chunks WHERE text ILIKE %s LIMIT 1", [f"%{w}%"]).fetchone()]  # fmt: skip
        if found:
            print(f"warning: the unanswerable set is not unanswerable, KB contains {found}")
    questions = QUESTIONS[: args.limit]
    if args.langs:  # the same questions in every language asked for
        questions = [
            q | {"q": q["q_by_lang"][lang], "lang": lang}
            for q in questions
            for lang in args.langs.split(",")
        ]
    jobs = [(q, run) for run in range(args.runs) for q in questions]
    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=args.parallel) as ex:
        rows = list(ex.map(lambda job: one(*job), jobs))
    wall = time.perf_counter() - t0
    raw_path.parent.mkdir(parents=True, exist_ok=True)
    raw_path.write_text(json.dumps({"rows": rows, "wall": wall}, ensure_ascii=False, indent=1), "utf-8")
    report_path.write_text("\n".join(report(rows, wall)) + "\n", "utf-8")
    print("\n".join(report(rows, wall)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
