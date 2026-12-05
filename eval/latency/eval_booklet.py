"""Eval of the production booklet reader (services/api/booklet), not of a bare prompt.

Run from the repo root with the API environment:
    services/api/.venv/bin/python eval/latency/eval_booklet.py                 # 17 variants, 204 calls, ~$0.6
    services/api/.venv/bin/python eval/latency/eval_booklet.py --variants orig --runs 3
    services/api/.venv/bin/python eval/latency/eval_booklet.py --quality       # photo checks, no model
    services/api/.venv/bin/python eval/latency/eval_booklet.py --rescore       # stored drafts, no model

The 12 photos of the 5 fictional booklets (data/03_Vaccination_booklets, golden rows in
eval/fixtures/booklets_golden.json) become phone-like variants (booklet_variants.py) and are uploaded
booklet by booklet through reader.extract_with_trace, as the API route does: prepare, read the
photos in parallel, rows -> records. Scored on what the pharmacist and the rules engine get: the
date with its precision, vaccine codes, evidence, the 8 traps, birth dates, sticker EXP dates
returned as doses, extra rows, wrong rows shown without the "check" highlight (silent errors),
photo-quality warnings, and whether the engine reaches the same verdicts as on the golden records.
"orig@1920" sends the originals at their full 1920 px instead of the 1500-px default.
--rescore re-runs the record rules (reader.assemble) on the stored model output, so a change in
booklet/entries.py is measured without new calls.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "services/api"))
sys.path.insert(0, str(Path(__file__).parent))

from booklet import photos as prep  # noqa: E402
from booklet import reader  # noqa: E402
from booklet_variants import VARIANTS  # noqa: E402
from contracts import Profile, seams  # noqa: E402
from contracts.booklet import BookletPageDraft  # noqa: E402
from contracts.enums import DatePrecision, Evidence  # noqa: E402
from contracts.records import VaccinationRecord  # noqa: E402
from llm.client import get_llm_settings  # noqa: E402

TODAY = date(2026, 12, 5)  # the golden was read on this day; two-digit years resolve against it
PHOTOS = ROOT / "data/03_Vaccination_booklets"
GOLDEN = json.loads((ROOT / "eval/fixtures/booklets_golden.json").read_text("utf-8"))["photos"]
CHECK_BELOW = 0.85  # apps/web context-panel.tsx: lower confidence or any flag -> "check" highlight
CANTON = "ZH"  # same profile and canton for both sides of the engine comparison
ALL = [*VARIANTS, "orig@1920"]
REPORT = Path(__file__).parent / "booklet_results.md"

# First product keyword of a golden row -> vaccine codes the record must carry.
VACCINES = {
    "dite": ["dtp"], "dtp": ["dtp"], "dt": ["dtp"], "td": ["dtp"], "boostrix": ["dtp"],
    "tétanos": ["dtp"], "tetanus": ["dtp"], "revaxis": ["dtp"], "infanrix": ["dtp"],
    "mmr": ["mmr"], "priorix": ["mmr"], "fsme": ["tbe"], "encepur": ["tbe"],
    "engerix": ["hepb"], "twinrix": ["hepa", "hepb"], "comirnaty": ["covid19"],
    "spikevax": ["covid19"], "vaxigrip": ["influenza"], "efluelda": ["influenza"],
    "shingrix": ["zoster"], "pneumovax": ["pneumococcal"], "mencevax": ["men_acwy"],
    "menveo": ["men_acwy"], "gardasil": ["hpv"], "bexsero": ["men_b"],
    "dukor": [],  # cholera: outside our vaccine list, must come back as not_tracked
}  # fmt: skip
QUALITY = ("photo_small", "photo_dark", "photo_blurry")


def cache_dir() -> Path:
    """.cache of the checkout that holds the price list (a worktree uses the main checkout's)."""
    for root in (ROOT, *ROOT.parents):
        if (root / ".cache/nebius_models.json").exists():
            return root / ".cache"
    return ROOT / ".cache"


RAW = cache_dir() / "bench/booklet_raw.json"


def prices() -> dict[str, tuple[float, float]]:
    path = cache_dir() / "nebius_models.json"
    if not path.exists():
        return {}
    api = json.loads(path.read_text("utf-8"))["api"]
    out = {}
    for m in api.get("data", api):
        p = m.get("pricing") or {}
        out[m["id"]] = (float(p.get("prompt") or 0), float(p.get("completion") or 0))
    return out


def booklets() -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for photo in GOLDEN:
        out.setdefault(photo.split("_p")[0], []).append(photo)
    return out


# ----------------------------------------------------------------------------- golden


def want_vaccines(g: dict) -> list[str]:
    return sorted(g.get("vac") or VACCINES[g["prod"][0]])  # vac: e.g. Infanrix hexa = dtp + hepb


def want_evidence(g: dict) -> Evidence:
    if "hearsay" not in g.get("trap", []):
        return Evidence.DOCUMENTED
    return Evidence.TRANSCRIBED if g["mark"] == "recopi" else Evidence.SELF_REPORTED


def gold_date(d: str) -> tuple[date, DatePrecision]:
    parts = [int(x) for x in d.split("-")]
    precision = [DatePrecision.YEAR, DatePrecision.MONTH, DatePrecision.DAY][len(parts) - 1]
    return date(*(parts + [1] * (3 - len(parts)))), precision


def golden_records(photos: list[str]) -> list[VaccinationRecord]:
    out = []
    for i, photo in enumerate(photos, start=1):
        for n, g in enumerate(GOLDEN[photo]["rows"], start=1):
            d, precision = gold_date(g["d"])
            out.append(VaccinationRecord(  # product name: the engine classifies pneumococcal by it
                id=f"g{i}-{n}", antigens=want_vaccines(g), product_raw=g["prod"][0], date=d,
                date_precision=precision, source="handwritten", evidence=want_evidence(g), page=i,
            ))  # fmt: skip
    return out


def when(r: VaccinationRecord) -> str | None:
    """A record's date as the golden writes it: YYYY, YYYY-MM or YYYY-MM-DD."""
    if r.date is None:
        return None
    iso = r.date.isoformat()
    return {DatePrecision.YEAR: iso[:4], DatePrecision.MONTH: iso[:7]}.get(r.date_precision, iso)


def highlighted(r: VaccinationRecord) -> bool:
    return r.confidence < CHECK_BELOW or bool(r.flags)


# ----------------------------------------------------------------------------- run


def trace_json(t: reader.PageTrace) -> dict:
    out = {k: v for k, v in vars(t).items() if k != "draft"}
    out["draft"] = t.draft.model_dump(mode="json") if t.draft else None
    return out


def run_job(variant: str, run: int, name: str, photos: list[str]) -> dict:
    base, _, side = variant.partition("@")
    max_side = int(side) if side else None
    images = [VARIANTS[base](PHOTOS / f"{p}.jpg") for p in photos]
    quality = []
    for i, data in enumerate(images, start=1):
        p = prep.prepare(data, i, max_side)
        quality.append({"brightness": p.brightness, "sharpness": p.sharpness, "uneven": p.uneven,
                        "sent": p.size, "warnings": p.warnings,
                        "upload_kb": round(len(data) / 1024)})  # fmt: skip
    t0 = time.perf_counter()
    res, traces = reader.extract_with_trace(images, TODAY, "eval", max_side=max_side)
    return {
        "variant": variant, "run": run, "booklet": name, "photos": photos,
        "wall": round(time.perf_counter() - t0, 2), "quality": quality,
        "result": res.model_dump(mode="json"), "traces": [trace_json(t) for t in traces],
    }  # fmt: skip


def run_all(variants: list[str], runs: int, parallel: int) -> dict:
    jobs = [(v, run, name, photos) for run in range(1, runs + 1) for v in variants
            for name, photos in booklets().items()]  # fmt: skip
    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=parallel) as pool:
        done = list(pool.map(lambda job: run_job(*job), jobs))
    s = get_llm_settings()
    return {
        "date": TODAY.isoformat(), "wall": round(time.perf_counter() - t0, 1),
        "model": s.nebius_vlm_model, "fallback_model": s.nebius_vlm_fallback_model,
        "timeout_s": s.vlm_timeout_s, "max_side": prep.MAX_SIDE, "parallel": parallel,
        "jobs": done,
    }  # fmt: skip


# ----------------------------------------------------------------------------- scoring


def records_of(job: dict, rebuild: bool) -> tuple[list[VaccinationRecord], date | None]:
    if rebuild:  # today's entries.py rules on the stored model output
        pages = [(t["index"], BookletPageDraft.model_validate(t["draft"]))
                 for t in job["traces"] if t["draft"]]  # fmt: skip
        records, birth, _, _ = reader.assemble(pages, TODAY)
        return records, birth
    res = job["result"]
    birth = date.fromisoformat(res["birth_date"]) if res["birth_date"] else None
    return [VaccinationRecord.model_validate(r) for r in res["entries"]], birth


def named(r: VaccinationRecord, g: dict) -> bool:
    return any(k in (r.product_raw or "").lower() for k in g["prod"])


def score_photo(gold: dict, recs: list[VaccinationRecord]) -> dict:
    """Pair golden rows with records: same date first, then the nearest date of the same vaccine
    (a misread digit or year, up to 10 years off), so a misread is one wrong row, not a missing
    row plus an extra one."""
    s = {"rows": len(gold["rows"]), "date": 0, "vaccine": 0, "evidence": 0, "all": 0,
         "near": 0, "missing": 0, "traps": 0, "traps_total": 0, "exp_leaks": 0, "extra": 0,
         "silent": 0, "records": len(recs), "highlighted": sum(map(highlighted, recs)),
         "notes": []}  # fmt: skip
    pool, pairs = list(recs), {}
    for i, g in enumerate(gold["rows"]):  # pass 1: exact date (and precision)
        cands = [r for r in pool if when(r) == g["d"]]
        pick = next((r for r in cands if sorted(r.antigens) == want_vaccines(g)), None) \
            or next((r for r in cands if named(r, g)), None) or (cands[0] if cands else None)  # fmt: skip
        if pick:
            pool.remove(pick)
            pairs[i] = pick
    for i, g in enumerate(gold["rows"]):  # pass 2: same vaccine or name, nearest date
        if i in pairs:
            continue
        gd = gold_date(g["d"])[0]
        cands = [r for r in pool if (sorted(r.antigens) == want_vaccines(g) and r.antigens)
                 or named(r, g)]  # fmt: skip
        cands = [r for r in cands if r.date is None or abs((r.date - gd).days) <= 3660]
        if cands:
            pick = min(cands, key=lambda r: abs((r.date - gd).days) if r.date else 9999)
            pool.remove(pick)
            pairs[i] = pick

    for i, g in enumerate(gold["rows"]):
        traps = g.get("trap", [])
        s["traps_total"] += len(traps)
        r = pairs.get(i)
        if r is None:
            s["missing"] += 1
            s["notes"].append(f"missing {g['d']} {g['prod'][0]}")
            continue
        want = want_vaccines(g)
        ok_date = when(r) == g["d"]
        ok_vaccine = sorted(r.antigens) == want and (bool(want) or "not_tracked" in r.flags)
        ok_evidence = r.evidence == want_evidence(g)
        s["date"] += ok_date
        s["near"] += not ok_date
        s["vaccine"] += ok_vaccine
        s["evidence"] += ok_evidence
        s["all"] += ok_date and ok_vaccine and ok_evidence
        if not (ok_date and ok_vaccine and ok_evidence):
            what = [k for k, ok in (("date", ok_date), ("vaccine", ok_vaccine),
                                    ("evidence", ok_evidence)) if not ok]  # fmt: skip
            got = f"{when(r)} {[a.value for a in r.antigens]} {r.evidence.value}"
            silent = not highlighted(r)
            s["silent"] += silent
            s["notes"].append(f"{'SILENT ' if silent else ''}wrong {'+'.join(what)}: "
                              f"{g['d']} {g['prod'][0]} -> {got} {r.flags} conf {r.confidence}")
        for t in traps:
            ok = {
                "covid_on_flu_page": "covid19" in r.antigens and "influenza" not in r.antigens
                and "section_mismatch" in r.flags,
                "hearsay": ok_evidence,
                "year_only": ok_date,
                "illegible": r.date is None or r.date_precision != DatePrecision.DAY,
            }[t]  # fmt: skip
            s["traps"] += ok
            if not ok:
                s["notes"].append(f"trap {t} failed: {when(r)} conf {r.confidence} {r.flags}")
    for r in pool:  # records no golden row explains
        exp = r.date is not None and r.date_precision != DatePrecision.YEAR \
            and r.date.isoformat()[:7] in gold["exp"]  # fmt: skip
        s["exp_leaks" if exp else "extra"] += 1
        silent = not highlighted(r)
        s["silent"] += silent
        s["notes"].append(f"{'SILENT ' if silent else ''}{'EXP as dose' if exp else 'extra'}: "
                          f"{when(r)} {r.product_raw!r} {r.flags} conf {r.confidence}")
    return s


def verdicts(records: list[VaccinationRecord], birth: date) -> dict[str, tuple]:
    profile = Profile(birth_date=birth, sex="f", residence_canton=CANTON)
    res = seams.assess(profile, records, TODAY, CANTON)
    return {v.vaccine.value: (v.status.value, v.due_date and v.due_date.isoformat(),
                              v.permission.value, v.doctor_required) for v in res.vaccines}  # fmt: skip


def score_job(job: dict, rebuild: bool) -> dict:
    records, birth = records_of(job, rebuild)
    photos = job["photos"]
    acc: dict = {"photos": len(photos), "notes": []}
    for i, photo in enumerate(photos, start=1):
        s = score_photo(GOLDEN[photo], [r for r in records if r.page == i])
        acc["notes"] += [f"{photo}: {n}" for n in s.pop("notes")]
        for k, v in s.items():
            acc[k] = acc.get(k, 0) + v
    gold_birth = next(date.fromisoformat(GOLDEN[p]["birth"]) for p in photos if "birth" in GOLDEN[p])
    acc["birth"] = birth == gold_birth
    if not acc["birth"]:
        acc["notes"].append(f"birth {birth} instead of {gold_birth}")
    ours, theirs = verdicts(records, gold_birth), verdicts(golden_records(photos), gold_birth)
    diff = sorted(v for v in theirs if ours.get(v) != theirs[v])
    acc["engine_same"], acc["engine_diff"], acc["engine_n"] = not diff, len(diff), len(theirs)
    for v in diff:
        acc["notes"].append(f"engine {v}: {ours.get(v)} instead of {theirs[v]}")
    acc["quality_warned"] = sum(any(w.split(":")[0] in QUALITY for w in q["warnings"])
                                for q in job["quality"])  # fmt: skip
    return acc


# ----------------------------------------------------------------------------- report


def p95(values: list[float]) -> float:
    values = sorted(values)
    return values[min(len(values) - 1, round(0.95 * (len(values) - 1)))]


def usd(trace: dict, price: dict) -> float:
    pin, pout = price.get(trace["model"] or "", (0.0, 0.0))
    u = trace["usage"] or {}
    return (u.get("prompt_tokens") or 0) * pin + (u.get("completion_tokens") or 0) * pout


def label(variant: str, run: int) -> str:
    return variant if run == 1 else f"{variant} #{run}"


def report(raw: dict, rebuild: bool) -> str:
    price = prices()
    groups: dict[str, list[dict]] = {}
    for job in raw["jobs"]:
        groups.setdefault(label(job["variant"], job["run"]), []).append(job)
    md = [
        "# Booklet reader eval (production pipeline)",
        "",
        f"Run {raw['date']} with `eval/latency/eval_booklet.py`: {len(raw['jobs'])} booklet uploads, "
        f"{sum(len(j['traces']) for j in raw['jobs'])} vision calls, model `{raw['model']}` "
        f"(fallback `{raw['fallback_model']}`, {raw['timeout_s']:.0f} s per attempt), "
        f"{raw['parallel']} booklets in flight, wall {raw['wall']:.0f} s"
        + (". Records rebuilt from the stored model output with the current entries.py." if rebuild else "."),
        "",
        ("Golden: 5 booklets, 12 photos, 68 rows, 8 traps (eval/fixtures/booklets_golden.json). "
        "**Rows right** = date with its precision, vaccine codes and evidence all right. "
        "**Silent errors** = wrong or invented records shown without the \"check\" highlight "
        f"(confidence ≥ {CHECK_BELOW} and no flag), the ones a pharmacist would not look at twice. "
        "**Engine** = booklets where the rules engine gives the same verdict for every vaccine "
        "(status, due date, permission, doctor) on our records as on the golden records. "
        "Golden caveat: B1 '19/1/16' (FSME) can also be read 19.11.16; the golden keeps 2016-01-19, "
        "which fits the FSME schedule."),
        "",
        ("| Variant | Rows right | Date | Vaccine | Traps | Birth | EXP as dose | Extra | Missing "
        "| Silent errors | Highlighted | Quality warning | Engine | Booklet s (med / max) | $ / booklet |"),
        "|" + "---|" * 15,
    ]
    details = []
    for name, jobs in groups.items():
        scores = [score_job(j, rebuild) for j in jobs]
        tot = {k: sum(s[k] for s in scores) for k in scores[0] if k != "notes"}
        traces = [t for j in jobs for t in j["traces"]]
        walls = [j["wall"] for j in jobs]
        cost = sum(usd(t, price) for t in traces) / len(jobs)
        md.append(
            f"| {name} | **{tot['all']}/{tot['rows']}** | {tot['date']} | {tot['vaccine']} "
            f"| {tot['traps']}/{tot['traps_total']} | {tot['birth']}/{len(jobs)} | {tot['exp_leaks']} "
            f"| {tot['extra']} | {tot['missing']} | **{tot['silent']}** "
            f"| {tot['highlighted']}/{tot['records']} | {tot['quality_warned']}/{tot['photos']} "
            f"| {tot['engine_same']}/{len(jobs)} | {statistics.median(walls):.1f} / {max(walls):.1f} "
            f"| {cost:.4f} |"
        )
        notes = [f"{j['booklet']}: {n}" for j, s in zip(jobs, scores, strict=True) for n in s["notes"]]
        if notes:
            details += [f"**{name}**", "", *[f"- {n}" for n in notes], ""]

    md += ["", "## Photo checks (prepare, no model)", "",
           (f"Thresholds (booklet/photos.py): small below {prep.SMALL_BELOW} px; dark: paper "
            f"brightness below {prep.DARK_BELOW}; blurry: sharpness below {prep.BLURRY_BELOW:.0f}, "
            f"judged only with paper brightness from {prep.DIM_BELOW} and uneven light below "
            f"{prep.UNEVEN_FROM}."), "",
           "| Variant | Paper brightness | Sharpness | Uneven light | Warnings | Upload KB (median) |",
           "|---|---|---|---|---|---|"]  # fmt: skip
    for name, jobs in groups.items():
        qs = [q for j in jobs for q in j["quality"]]
        warns: dict[str, int] = {}
        for q in qs:
            for w in q["warnings"]:
                warns[w.split(":")[0]] = warns.get(w.split(":")[0], 0) + 1
        b = [q["brightness"] for q in qs if q["brightness"] is not None]
        sh = [q["sharpness"] for q in qs if q["sharpness"] is not None]
        un = [q.get("uneven") or 0 for q in qs if q["brightness"] is not None]
        md.append(f"| {name} | {min(b):.0f}–{max(b):.0f} | {min(sh):.0f}–{max(sh):.0f} | "
                  f"{min(un):.2f}–{max(un):.2f} | "
                  f"{', '.join(f'{k} {v}' for k, v in sorted(warns.items())) or '—'} | "
                  f"{statistics.median(q['upload_kb'] for q in qs):.0f} |")

    traces = [t for j in raw["jobs"] for t in j["traces"]]
    secs = [t["seconds"] for t in traces if not t["error"]]
    models: dict[str, int] = {}
    for t in traces:
        models[t["model"] or "error"] = models.get(t["model"] or "error", 0) + 1
    tokens_in = [(t["usage"] or {}).get("prompt_tokens") or 0 for t in traces if t["usage"]]
    tokens_out = [(t["usage"] or {}).get("completion_tokens") or 0 for t in traces if t["usage"]]
    md += ["", "## Calls", "",
           (f"- {len(traces)} calls; answered by {models}; fallback used "
           f"{sum(t['fallback'] for t in traces)}; failed {sum(bool(t['error']) for t in traces)}."),
           f"- Seconds per photo: median {statistics.median(secs):.1f}, p95 {p95(secs):.1f}, "
           f"max {max(secs):.1f}." if secs else "- No call answered.",
           f"- Tokens per photo: input median {statistics.median(tokens_in):.0f}, output median "
           f"{statistics.median(tokens_out):.0f}." if tokens_in else "",
           f"- Cost of this run: ${sum(usd(t, price) for t in traces):.2f}.",
           "", "## Every miss", "", *details]  # fmt: skip
    return "\n".join(md) + "\n"


def quality_only(variants: list[str]) -> None:
    print("| Variant | Photo | Paper brightness | Sharpness | Uneven light | Warnings |")
    print("|---|---|---|---|---|---|")
    for v in variants:
        base, _, side = v.partition("@")
        for photo in GOLDEN:
            p = prep.prepare(VARIANTS[base](PHOTOS / f"{photo}.jpg"), 1, int(side) if side else None)
            print(f"| {v} | {photo} | {p.brightness} | {p.sharpness} | {p.uneven} | "
                  f"{', '.join(p.warnings)} |")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--variants", default=",".join(ALL), help="comma list; name@px sets the side")
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--parallel", type=int, default=2, help="booklets in flight at once")
    ap.add_argument("--quality", action="store_true", help="photo checks only, no model calls")
    ap.add_argument("--rescore", action="store_true", help="re-run entries.py on stored drafts")
    ap.add_argument("--raw", type=Path, default=RAW)
    ap.add_argument("--out", type=Path, default=REPORT)
    args = ap.parse_args()
    variants = args.variants.split(",")
    unknown = [v for v in variants if v.partition("@")[0] not in VARIANTS]
    if unknown:
        raise SystemExit(f"unknown variants {unknown}; known: {list(VARIANTS)}")
    if args.quality:
        quality_only(variants)
        return
    if args.rescore:
        raw = json.loads(args.raw.read_text("utf-8"))
    else:
        if not get_llm_settings().nebius_api_key:
            raise SystemExit("NEBIUS_API_KEY is not set (repo-root .env)")
        raw = run_all(variants, args.runs, args.parallel)
        args.raw.parent.mkdir(parents=True, exist_ok=True)
        args.raw.write_text(json.dumps(raw, ensure_ascii=False, indent=1), "utf-8")
    text = report(raw, args.rescore)
    args.out.write_text(text, "utf-8")
    print(text)


if __name__ == "__main__":
    main()
