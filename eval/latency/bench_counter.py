"""The counter screen's requests against a running API, DE and FR side by side.

Run the API first (sign-in off: AUTH_USERS=), then from the repo root:
    services/api/.venv/bin/python eval/latency/bench_counter.py --conc 1,5 --booklet both

What the screen does (apps/web/src/components/counter/counter.tsx), replayed per question:
  /api/parse (question only)  ->  /api/reference and /api/decide at once (the session context:
  booklet records, pharmacy canton)  ->  the answer screen when the documents' answer is in.
With a booklet, /api/booklet/extract of its photos runs while the question is parsed (the
pharmacist drops the photos during the parse). "Screen s" = what the pharmacist waits for:
max(parse, photos) + max(decide, reference). Follow-up answers are not simulated: the engine
asks them instantly and the documents' answer is fetched meanwhile.

Scored per question and language: the plan, the engine's verdicts (vaccine -> status, due date,
permission), whether the documents answered, the citations' documents and the answer's
language. DE and FR must agree on plan, verdicts and "answered". Rows go to
.cache/bench/counter_raw.jsonl; the summary is printed as markdown.
"""

from __future__ import annotations

import argparse
import json
import statistics
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
API = "http://localhost:8000"
RAW = ROOT / ".cache/bench/counter_raw.jsonl"
CASES = json.loads((ROOT / "eval/fixtures/counter_cases.json").read_text("utf-8"))["cases"]
PHOTOS = [ROOT / "data/03_Vaccination_booklets" / n for n in ("B2_Rochat_p1-2.jpg", "B2_Rochat_p3-4.jpg")]
FR_WORDS = {"le", "la", "les", "des", "est", "une", "pour", "vaccin", "vaccination", "avec", "dans"}
DE_WORDS = {"der", "die", "das", "und", "ist", "eine", "für", "impfung", "mit", "bei", "wird"}


def post(path: str, body: dict | bytes, ctype: str = "application/json") -> tuple[dict, float, str]:
    data = json.dumps(body).encode() if isinstance(body, dict) else body
    req = urllib.request.Request(API + path, data=data, headers={"Content-Type": ctype})
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read()), time.perf_counter() - t0, r.headers.get("Server-Timing", "")
    except urllib.error.HTTPError as e:
        return {"error": e.code, "detail": e.read().decode()[:200]}, time.perf_counter() - t0, ""


def photos_body() -> tuple[bytes, str]:
    boundary = "----bench" + str(time.time_ns())
    parts = []
    for p in PHOTOS:
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="images"; '
                     f'filename="{p.name}"\r\nContent-Type: image/jpeg\r\n\r\n'.encode()
                     + p.read_bytes() + b"\r\n")  # fmt: skip
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def language(text: str) -> str:
    words = set(text.lower().replace("’", " ").replace("'", " ").split())
    fr, de = len(words & FR_WORDS), len(words & DE_WORDS)
    return "fr" if fr > de else "de" if de > fr else "?"


def one(case: dict, lang: str, booklet: bool) -> dict:
    q = case["q"][lang]
    canton = case["expect"].get("canton") or "ZH"
    t0 = time.perf_counter()
    with ThreadPoolExecutor(2) as pool:
        parsing = pool.submit(post, "/api/parse", {"question": q, "lang": lang, "records": [],
                                                   "facts": {}})  # fmt: skip
        reading = pool.submit(post, "/api/booklet/extract", *photos_body()) if booklet else None
        parsed, t_parse, st_parse = parsing.result()
        book, t_book = (reading.result()[:2] if reading else ({}, 0.0))
    row = {"id": case["id"], "lang": lang, "booklet": booklet, "t_parse": t_parse,
           "t_booklet": t_book}  # fmt: skip
    if "error" in parsed:
        return row | {"error": f"parse {parsed['error']}", "t_screen": time.perf_counter() - t0}
    records = book.get("entries", []) if booklet else []
    born = book.get("birth_date") if booklet else None
    req = {"question": q, "lang": lang, "parsed": parsed["parsed"], "records": records,
           "profile": {"birth_date": born, "conditions": []} if born else None,
           "pharmacy_canton": canton, "facts": {}}  # fmt: skip
    plan = parsed["plan"]
    with ThreadPoolExecutor(2) as pool:
        ref = pool.submit(post, "/api/reference", req) if plan != "rules" and plan != "unknown" else None
        dec = pool.submit(post, "/api/decide", req) if plan in ("rules", "rules+rag") else None
        reference, t_ref, st_ref = ref.result() if ref else ({}, 0.0, "")
        decision, t_dec = dec.result()[:2] if dec else ({}, 0.0)
    verdicts = {v["vaccine"]: (v["status"], v.get("due_date"), v.get("permission"))
                for v in (decision.get("assessment") or {}).get("vaccines", [])}  # fmt: skip
    answer = reference.get("answer") or ""
    return row | {
        "plan": plan,
        "t_reference": t_ref,
        "t_decide": t_dec,
        "t_screen": time.perf_counter() - t0,
        "server_timing": st_ref,
        "kind": reference.get("kind"),
        "answered": reference.get("kind") == "rag",
        "docs": sorted({c["doc"] for c in reference.get("citations", [])}),
        "answer_lang": language(answer) if reference.get("kind") == "rag" else None,
        "verdicts": {k: list(v) for k, v in verdicts.items()},
        "missing": decision.get("missing", []),
        "error": reference.get("error") or decision.get("error"),
        "answer": answer[:200],
    }


def pct(xs: list[float], p: float) -> float:
    xs = sorted(xs)
    return xs[min(len(xs) - 1, round(p / 100 * (len(xs) - 1)))] if xs else float("nan")


def summary(rows: list[dict], label: str) -> None:
    print(f"\n### {label}: {len(rows)} runs")
    print("| Lang | Runs | Errors | Answered by documents | Answer in its language | "
          "Screen s median / p90 / max | Parse s median / p90 | Documents s median / p90 | "
          "Photos s median |\n|---|---|---|---|---|---|---|---|---|")  # fmt: skip
    for lang in ("de", "fr"):
        rs = [r for r in rows if r["lang"] == lang]
        ok = [r for r in rs if not r.get("error")]
        ref = [r for r in ok if r.get("t_reference")]
        ans = [r for r in ref if r["answered"]]
        own = [r for r in ans if r["answer_lang"] == lang]
        scr = [r["t_screen"] for r in ok]
        par = [r["t_parse"] for r in ok]
        doc = [r["t_reference"] for r in ref]
        bk = [r["t_booklet"] for r in ok if r["booklet"]]
        print(f"| {lang} | {len(rs)} | {len(rs) - len(ok)} | {len(ans)}/{len(ref)} | "
              f"{len(own)}/{len(ans)} | {statistics.median(scr):.1f} / {pct(scr, 90):.1f} / "
              f"{max(scr):.1f} | {statistics.median(par):.2f} / {pct(par, 90):.2f} | "
              f"{statistics.median(doc) if doc else float('nan'):.1f} / {pct(doc, 90):.1f} | "
              f"{statistics.median(bk) if bk else float('nan'):.1f} |")  # fmt: skip
    pairs: dict = {}
    for r in rows:
        pairs.setdefault((r["id"], r["booklet"], r.get("rep", 0)), {})[r["lang"]] = r
    same_plan = same_verdict = same_answered = n = 0
    diffs = []
    for key, by in pairs.items():
        if "de" not in by or "fr" not in by or by["de"].get("error") or by["fr"].get("error"):
            continue
        n += 1
        de, fr = by["de"], by["fr"]
        same_plan += de["plan"] == fr["plan"]
        same_verdict += de["verdicts"] == fr["verdicts"]
        same_answered += de["answered"] == fr["answered"]
        if de["plan"] != fr["plan"] or de["verdicts"] != fr["verdicts"] or de["answered"] != fr["answered"]:
            diffs.append((key, de["plan"], fr["plan"], de["answered"], fr["answered"],
                          de["verdicts"], fr["verdicts"]))  # fmt: skip
    print(f"\nDE = FR: plan {same_plan}/{n}, engine verdicts {same_verdict}/{n}, "
          f"documents answered {same_answered}/{n}")  # fmt: skip
    for d in diffs[:12]:
        print("  differs:", d)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--conc", default="1,5")
    ap.add_argument("--booklet", choices=["no", "yes", "both"], default="both")
    ap.add_argument("--reps", type=int, default=1)
    ap.add_argument("--tag", default="")
    a = ap.parse_args()
    modes = {"no": [False], "yes": [True], "both": [False, True]}[a.booklet]
    RAW.parent.mkdir(parents=True, exist_ok=True)
    for c in [int(x) for x in a.conc.split(",")]:
        jobs = [(case, lang, b, rep) for rep in range(a.reps) for b in modes for case in CASES
                for lang in ("de", "fr")]  # fmt: skip
        t0 = time.perf_counter()
        with ThreadPoolExecutor(c) as pool:
            rows = list(pool.map(lambda j: one(j[0], j[1], j[2]) | {"rep": j[3]}, jobs))
        wall = time.perf_counter() - t0
        with RAW.open("a", encoding="utf-8") as out:
            for r in rows:
                out.write(json.dumps(r | {"conc": c, "tag": a.tag}, ensure_ascii=False) + "\n")
        summary(rows, f"{c} pharmacist(s) at once, wall {wall:.0f} s {a.tag}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
