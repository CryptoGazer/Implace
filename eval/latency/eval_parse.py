"""Eval of the production question parser (services/api/llm/questions.py), not of a bare prompt.

Run from the repo root with the API environment (about 190 calls, ~$0.04, ~1 min):
    services/api/.venv/bin/python eval/latency/eval_parse.py
    services/api/.venv/bin/python eval/latency/eval_parse.py --only counter
Data: eval/fixtures/counter_cases.json (17 situations x 5 languages), eval/fixtures/parse_cantonal.json,
eval/fixtures/parse_intent.json (AGY-B2: the person at the counter is 'decision', knowledge is
'reference'; 44 questions in DE and FR), eval/fixtures/parse_facts.json (the context fix, llm/facts.py:
which engine follow-up questions a message answers for the patient; 68 messages in DE and FR).
Every call is scored twice: the model's JSON alone and after llm/glossary.py, so the table shows
what the glossary adds. Prints accuracy per language, language invariance, out-of-list vaccines
reported where none were asked, misses, fallbacks and latency.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "services/api"))

from llm.client import LLMUnavailable  # noqa: E402
from llm.questions import parse_with_trace, to_parsed  # noqa: E402

LANGS = ["de", "fr", "it", "rm", "en"]
IMMUNO = {"immunodeficiency", "immunosuppressive_therapy"}


def canon(values) -> set[str]:
    return {"immuno" if v in IMMUNO else v for v in (values or [])}


def items(only: str | None) -> list[dict]:
    out = []
    if only in (None, "counter"):
        cases = json.loads((ROOT / "eval/fixtures/counter_cases.json").read_text("utf-8"))["cases"]
        out += [{"id": f"{c['id']}:{lang}", "case": c["id"], "lang": lang, "q": c["q"][lang],
                 "expect": c["expect"], "set": "counter"} for c in cases for lang in LANGS]
    if only in (None, "cantonal"):
        gen = json.loads((ROOT / "eval/fixtures/parse_cantonal.json").read_text("utf-8"))["items"]
        out += [dict(i, set="cantonal") for i in gen]
    if only in (None, "intent"):
        gen = json.loads((ROOT / "eval/fixtures/parse_intent.json").read_text("utf-8"))["items"]
        out += [dict(i, set="intent") for i in gen]
    if only in (None, "facts"):
        gen = json.loads((ROOT / "eval/fixtures/parse_facts.json").read_text("utf-8"))["items"]
        out += [dict(i, set="facts") for i in gen]
    return out


def score(exp: dict, p: dict | None) -> dict:
    if p is None:
        return {"error": False}
    ok = {}
    if "intent" in exp:
        ok["intent"] = p["intent"] in (exp["intent"] if isinstance(exp["intent"], list) else [exp["intent"]])
    for key in ("age", "canton"):
        if key in exp:
            ok[key] = p[key] == exp[key]
    for key in ("vaccines", "conds"):
        if key in exp:
            req, allow = canon(exp[key]["req"]), canon(exp[key].get("allow"))
            ok[key] = req <= canon(p[key]) <= req | allow
    if "asks" in exp:
        ok["asks"] = set(exp["asks"]["req"]) <= set(p["asks"])
    if "facts" in exp:
        got = p.get("fact_updates") or {}
        req, allow = exp["facts"]["req"], set(exp["facts"].get("allow", []))
        ok["facts"] = all(got.get(k) is v for k, v in req.items()) and set(got) <= set(req) | allow
    if exp.get("other_vaccines") == "nonempty":
        ok["other_vaccines"] = bool(p["other_vaccines"])
    return ok


def key(p: dict | None, strict: bool) -> tuple | None:
    """What must match across the 5 languages: the facts, plus the asked topics when strict."""
    if p is None:
        return None
    k = (p["intent"], tuple(sorted(canon(p["vaccines"]))), p["age"], p["canton"],
         tuple(sorted(canon(p["conds"]))))
    return k + (tuple(sorted(p["asks"])),) if strict else k


def invariant(rs: list[dict], field: str, strict: bool) -> int:
    cases: dict[str, list] = {}
    for r in rs:
        cases.setdefault(r["item"]["case"], []).append(key(r[field], strict))
    return sum(None not in ks and len(set(ks)) == 1 for ks in cases.values())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=["counter", "cantonal", "intent", "facts"])
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()

    def one(item: dict) -> dict:
        t0 = time.perf_counter()
        try:
            parsed, r = parse_with_trace(item["q"], item["lang"])
        except LLMUnavailable as e:
            return {"item": item, "p": None, "raw": None, "t": time.perf_counter() - t0,
                    "model": None, "fallback": True, "error": str(e)}
        p = parsed.model_dump(mode="json")
        raw = to_parsed(r.data, item["q"]).model_dump(mode="json")
        return {"item": item, "p": p, "raw": raw, "t": time.perf_counter() - t0,
                "model": r.model, "fallback": r.fallback_used}

    data = items(args.only)
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        res = list(ex.map(one, data))
    for r in res:
        r["ok"], r["ok_raw"] = score(r["item"]["expect"], r["p"]), score(r["item"]["expect"], r["raw"])

    rows = ["| Set | Parse | All facts right | " + " | ".join(LANGS) + " | Same facts, 5 langs "
            "| Same facts + topic | Out-of-list where none asked |", "|" + "---|" * 11]
    for name in ("counter", "cantonal", "intent", "facts"):
        rs = [r for r in res if r["item"]["set"] == name]
        if not rs:
            continue
        for label, field, okf in (("model only", "raw", "ok_raw"), ("model + glossary", "p", "ok")):
            good = sum(all(r[okf].values()) for r in rs)
            by_lang = []
            for lang in LANGS:
                lr = [r for r in rs if r["item"]["lang"] == lang]
                by_lang.append(f"{sum(all(r[okf].values()) for r in lr)}/{len(lr)}" if lr else "—")
            n_cases = len({r["item"]["case"] for r in rs})
            inv = (f"{invariant(rs, field, False)}/{n_cases}", f"{invariant(rs, field, True)}/{n_cases}") \
                if name == "counter" else ("—", "—")
            stray = sum(bool((r[field] or {}).get("other_vaccines"))
                        and r["item"]["expect"].get("other_vaccines") != "nonempty" for r in rs)
            rows.append(f"| {name} ({len(rs)}) | {label} | **{good / len(rs):.0%}** ({good}) | "
                        + " | ".join(by_lang) + f" | {inv[0]} | {inv[1]} | {stray} |")
    print("\n" + "\n".join(rows))

    print("\nMisses after the glossary:")
    for r in res:
        if not all(r["ok"].values()):
            bad = [k for k, v in r["ok"].items() if not v]
            got = {k: (r["p"] or {}).get(k) for k in bad}
            print(f"  {r['item']['id']:12s} {got}  <- {r['item']['q'][:90]}")
    neg = [r for r in res if r["item"]["set"] == "facts" and r["item"].get("kind") == "neg"]
    if neg:
        made_up = [r for r in neg if set((r["p"] or {}).get("fact_updates") or {})
                   - set(r["item"]["expect"]["facts"].get("allow", []))]
        print(f"\nFacts made up for the patient (negative messages): {len(made_up)}/{len(neg)}")
        for r in made_up:
            print(f"  {r['item']['id']:10s} {r['p']['fact_updates']}  <- {r['item']['q'][:90]}")
    print("\nOut-of-list vaccines reported where none were asked:")
    for r in res:
        if (r["p"] or {}).get("other_vaccines") and r["item"]["expect"].get("other_vaccines") != "nonempty":
            print(f"  {r['item']['id']:12s} {r['p']['other_vaccines']}  <- {r['item']['q'][:90]}")

    t = sorted(r["t"] for r in res)
    models = {m: sum(r["model"] == m for r in res) for m in {r["model"] for r in res}}
    print(f"\ncalls {len(res)}; answered by {models}; fallback used {sum(r['fallback'] for r in res)}; "
          f"errors {sum('error' in r for r in res)}; seconds median {statistics.median(t):.2f}, "
          f"p95 {t[int(0.95 * (len(t) - 1))]:.2f}, max {t[-1]:.1f}")


if __name__ == "__main__":
    main()
