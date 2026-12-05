"""Nebius Token Factory under load: latency, queueing and errors per model and concurrency.

Run from the repo root with the API environment (reads .env, never prints the key):
    services/api/.venv/bin/python eval/latency/bench_nebius.py payloads        # build real requests once
    services/api/.venv/bin/python eval/latency/bench_nebius.py load --roles parse,rag --conc 1,4,8
    services/api/.venv/bin/python eval/latency/bench_nebius.py load --models Inkling,Lightning
    services/api/.venv/bin/python eval/latency/bench_nebius.py monitor --minutes 60 --every 90
    services/api/.venv/bin/python eval/latency/bench_nebius.py report          # tables from the raw files

Every request is a production one: the parse prompt and schema of llm/questions.py on counter
questions (DE and FR), the RAG messages of llm/rag.py with the 8 passages search really returns
(DE and FR), a booklet photo with the reader prompt (booklet/reader.py), a query embedding. Calls
go through llm.client._call (strict JSON schema, thinking off, temperature 0) with a 30 s timeout
instead of the production 3-6 s, so the true tail of the queue is measured, not our cut-off.
Raw rows: .cache/bench/nebius_load.jsonl, .cache/bench/nebius_monitor.jsonl (git-ignored).
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "services/api"))

from llm import client  # noqa: E402

CACHE = ROOT / ".cache/bench"
PAYLOADS = CACHE / "nebius_payloads.json"
LOAD = CACHE / "nebius_load.jsonl"
MONITOR = CACHE / "nebius_monitor.jsonl"
TODAY = date(2026, 12, 5)
TIMEOUT_S = 30.0

CANDIDATES = {
    "parse": [
        "thinkingmachines/Inkling-2-Small",
        "deepseek-ai/DeepSeek-V4.1-Flash-1017",
        "deepseek-ai/DeepSeek-V4.1-Flash-1017-fast",
        "nvidia/Nemotron-3_5-Lightning",
        "zai-org/GLM-5.3-Flash",
        "Qwen/Qwen3-30B-A3B-Instruct-2507",
        "Qwen/Qwen3.8-27B",
    ],
    "rag": [
        "deepseek-ai/DeepSeek-V4.1-Flash-1017",
        "deepseek-ai/DeepSeek-V4.1-Flash-1017-fast",
        "moonshotai/Kimi-K3.1-Pro",
        "zai-org/GLM-5.3",
        "nvidia/Nemotron-3-Ultra-550b-a55b",
        "MiniMaxAI/MiniMax-M3",
        "nvidia/Nemotron-3_5-Lightning",
        "Qwen/Qwen3.8-27B",
    ],
    "vlm": [
        "Qwen/Qwen3.8-27B",
        "nvidia/Nemotron-3.5-Super-VL",
        "deepseek-ai/DeepSeek-V4.1-Flash-1017",
        "zai-org/GLM-5.3-Flash",
    ],
    "embed": ["Qwen/Qwen3-Embedding-8B"],
}
PRODUCTION = {
    "parse": "thinkingmachines/Inkling-2-Small",
    "rag": "deepseek-ai/DeepSeek-V4.1-Flash-1017",
    "rag_review": "moonshotai/Kimi-K3.1-Pro",
    "vlm": "Qwen/Qwen3.8-27B",
    "vlm_fallback": "nvidia/Nemotron-3.5-Super-VL",
    "embed": "Qwen/Qwen3-Embedding-8B",
}


# ----------------------------------------------------------------------------- payloads


def build_payloads() -> None:
    """Real requests of every role, built once with the production code (needs DB + Nebius)."""
    from booklet import photos as prep
    from booklet import reader
    from contracts import Lang, seams
    from kb import search
    from llm import questions, rag

    cases = json.loads((ROOT / "eval/fixtures/counter_cases.json").read_text("utf-8"))["cases"]
    parse = []
    for case in cases:
        for lang in ("de", "fr"):
            q = case["q"][lang]
            parse.append({"lang": lang, "messages": [{"role": "user", "content": questions.PROMPT + q}]})
    search.vaccine_tags(None, wait=True)
    rag_msgs = []
    for lang, q in (
        ("de", "Kann man Shingrix und die Grippeimpfung am selben Tag geben?"),
        ("fr", "Peut-on administrer Shingrix et le vaccin contre la grippe le même jour ?"),
        ("de", "Frau, 45 Jahre, wohnt in Zürich. Was ist mit FSME?"),
        ("fr", "Femme de 45 ans, habite à Zurich. Et l'encéphalite à tiques ?"),
    ):
        parsed = seams.parse_question(q, Lang(lang))
        chunks = seams.search_kb(q, parsed.q_de, TODAY, parsed.vaccines, lang=Lang(lang),
                                 asks=parsed.asks)  # fmt: skip
        chunks = search.pick_editions(chunks, lang)[: search.TOP_K]
        rag_msgs.append({"lang": lang, "messages": rag.messages(q, Lang(lang), chunks)})
    photo_dir = ROOT / "data/03_Vaccination_booklets"
    vlm = []
    for name in ("B1_Meier_p3-4.jpg", "B2_Rochat_p3-4.jpg"):
        p = prep.prepare((photo_dir / name).read_bytes(), 1)
        content = [{"type": "text", "text": reader.prompt(TODAY)},
                   {"type": "image_url", "image_url": {"url": p.data_url}}]  # fmt: skip
        vlm.append({"lang": name, "messages": [{"role": "user", "content": content}]})
    CACHE.mkdir(parents=True, exist_ok=True)
    PAYLOADS.write_text(json.dumps({"parse": parse, "rag": rag_msgs, "vlm": vlm}), "utf-8")
    print(f"payloads: parse {len(parse)}, rag {len(rag_msgs)}, vlm {len(vlm)} -> {PAYLOADS}")


def schemas() -> dict:
    from booklet import reader
    from llm import questions, rag

    return {"parse": (questions.SCHEMA, 600), "rag": (rag.SCHEMA, 900),
            "vlm": (reader.PHOTO_SCHEMA, reader.MAX_TOKENS)}  # fmt: skip


# ----------------------------------------------------------------------------- one call


def call(role: str, model: str, payload: dict) -> dict:
    s = client.get_llm_settings()
    t0 = time.perf_counter()
    row = {"role": role, "model": model, "lang": payload.get("lang"), "t0": time.time()}
    try:
        if role == "embed":
            resp = client._post(
                s.nebius_base_url.rstrip("/") + "/embeddings", s.nebius_api_key,
                {"model": model, "input": payload["texts"], "dimensions": s.embed_dim}, TIMEOUT_S,
            )  # fmt: skip
            row["ok"] = len(resp.get("data", [])) == len(payload["texts"])
            row["out_tokens"] = 0
        else:
            schema, max_tokens = schemas()[role]
            _, usage = client._call(s, model, payload["messages"], schema, max_tokens, TIMEOUT_S)
            row["ok"] = True
            row["out_tokens"] = usage.get("completion_tokens", 0)
            row["in_tokens"] = usage.get("prompt_tokens", 0)
    except Exception as e:  # noqa: BLE001 - every failure is a data point
        row["ok"] = False
        row["error"] = f"{type(e).__name__}: {str(e)[:120]}"
    row["s"] = round(time.perf_counter() - t0, 3)
    return row


def payloads_for(role: str, data: dict) -> list[dict]:
    if role == "embed":
        texts = [p["messages"][0]["content"].rsplit("Question: ", 1)[-1] for p in data["parse"]]
        return [{"lang": "de" if i % 2 == 0 else "fr", "texts": [t]} for i, t in enumerate(texts)]
    return data[role]


# ----------------------------------------------------------------------------- load


def load(roles: list[str], models_filter: list[str], conc: list[int], per_level: int) -> None:
    data = json.loads(PAYLOADS.read_text("utf-8"))
    with LOAD.open("a", encoding="utf-8") as out:
        for role in roles:
            for model in CANDIDATES[role]:
                if models_filter and not any(f.lower() in model.lower() for f in models_filter):
                    continue
                items = payloads_for(role, data)
                for c in conc:
                    n = max(per_level, 2 * c)
                    jobs = [items[i % len(items)] for i in range(n)]
                    t0 = time.perf_counter()
                    with ThreadPoolExecutor(max_workers=c) as pool:
                        rows = list(pool.map(lambda p, m=model: call(role, m, p), jobs))
                    wall = time.perf_counter() - t0
                    for r in rows:
                        r.update(conc=c, run=datetime.now(UTC).isoformat(timespec="seconds"))
                        out.write(json.dumps(r) + "\n")
                    out.flush()
                    print(line(role, model, c, rows, wall), flush=True)


def pct(xs: list[float], p: float) -> float:
    xs = sorted(xs)
    return xs[min(len(xs) - 1, round(p / 100 * (len(xs) - 1)))] if xs else float("nan")


def line(role: str, model: str, c: int, rows: list[dict], wall: float | None = None) -> str:
    ok = [r for r in rows if r["ok"]]
    t = [r["s"] for r in ok]
    tok = sum(r.get("out_tokens", 0) for r in ok)
    errs = len(rows) - len(ok)
    over6 = sum(1 for r in ok if r["s"] > 6)
    med = statistics.median(t) if t else float("nan")
    tps = (tok / sum(t)) if t and tok else 0
    w = f" wall {wall:5.1f}s" if wall else ""
    return (f"| {role} | {model} | {c} | {len(rows)} | {med:.2f} | {pct(t, 90):.2f} | "
            f"{pct(t, 95):.2f} | {max(t) if t else float('nan'):.2f} | {over6} | {errs} | "
            f"{tps:.0f} |{w}")  # fmt: skip


# ----------------------------------------------------------------------------- monitor


def monitor(minutes: float, every: float) -> None:
    """One production call per role every `every` seconds: the queue over time."""
    data = json.loads(PAYLOADS.read_text("utf-8"))
    end = time.time() + minutes * 60
    i = 0
    with MONITOR.open("a", encoding="utf-8") as out:
        while time.time() < end:
            jobs = [
                ("parse", PRODUCTION["parse"], data["parse"][i % len(data["parse"])]),
                ("rag", PRODUCTION["rag"], data["rag"][i % len(data["rag"])]),
                ("rag", PRODUCTION["rag_review"], data["rag"][i % len(data["rag"])]),
                ("vlm", PRODUCTION["vlm"], data["vlm"][i % len(data["vlm"])]),
                ("embed", PRODUCTION["embed"], payloads_for("embed", data)[i % 34]),
            ]
            with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
                rows = list(pool.map(lambda j: call(*j), jobs))
            stamp = datetime.now(UTC).isoformat(timespec="seconds")
            for r in rows:
                r["at"] = stamp
                out.write(json.dumps(r) + "\n")
            out.flush()
            print(stamp, " ".join(f"{r['model'].split('/')[-1][:14]}={r['s']:.1f}"
                                  f"{'' if r['ok'] else '!'}" for r in rows), flush=True)  # fmt: skip
            i += 1
            time.sleep(max(0.0, every - (time.time() % every)))


# ----------------------------------------------------------------------------- report


HEAD = ("| Role | Model | Concurrent | Calls | Median s | p90 s | p95 s | Max s | > 6 s | Errors | "
        "Tok/s |\n|---|---|---|---|---|---|---|---|---|---|---|")  # fmt: skip


def report() -> None:
    rows = [json.loads(x) for x in LOAD.read_text("utf-8").splitlines() if x.strip()]
    groups: dict = {}
    for r in rows:
        groups.setdefault((r["role"], r["model"], r["conc"]), []).append(r)
    print(HEAD)
    for (role, model, c), rs in sorted(groups.items()):
        print(line(role, model, c, rs))
    if MONITOR.exists():
        mon = [json.loads(x) for x in MONITOR.read_text("utf-8").splitlines() if x.strip()]
        print("\nMonitor:", len(mon), "calls")
        by: dict = {}
        for r in mon:
            by.setdefault((r["role"], r["model"]), []).append(r)
        print(HEAD)
        for (role, model), rs in sorted(by.items()):
            print(line(role, model, 1, rs))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("part", choices=["payloads", "load", "monitor", "report"])
    ap.add_argument("--roles", default="parse,rag,vlm,embed")
    ap.add_argument("--models", default="")
    ap.add_argument("--conc", default="1,4,8,16")
    ap.add_argument("--per-level", type=int, default=8)
    ap.add_argument("--minutes", type=float, default=60)
    ap.add_argument("--every", type=float, default=90)
    a = ap.parse_args()
    if a.part == "payloads":
        build_payloads()
    elif a.part == "load":
        print(HEAD)
        load(a.roles.split(","), [m for m in a.models.split(",") if m],
             [int(c) for c in a.conc.split(",")], a.per_level)  # fmt: skip
    elif a.part == "monitor":
        monitor(a.minutes, a.every)
    else:
        report()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
