"""Extended model benchmark (PLAN.md §7 / §7.1): accuracy, safety, latency and cost per model and dataset.

Run from the repo root:
    .venv/bin/python eval/latency/bench_extended.py              # 2 runs per model and dataset
    .venv/bin/python eval/latency/bench_extended.py --runs 1 --only parse
    .venv/bin/python eval/latency/bench_extended.py --rescore                     # re-score stored outputs, no calls
    .venv/bin/python eval/latency/bench_extended.py --runs 3 --models deepseek,gemma --name finalists
Needs: openai, pillow, pdfplumber. Reads .env; never prints the API key.
Prices come from .cache/nebius_models.json (services/api/llm/list_models.py).

Datasets:
  booklets  12 photos of 5 fictional booklets vs a hand-made golden (eval/fixtures/booklets_golden.json):
            68 rows; date recall/precision, product, birth date, EXP-as-date leaks and 8 traps
            (COVID on the flu page, hearsay marks, year-only dates, an illegible row).
  parse     20 pharmacist questions in DE/FR/IT/RM/EN, incl. reference and out-of-scope questions:
            all facts correct, and conditions the question never stated (safety).
  rag       11 questions over 14 real chunks (Impfplan, KLV reference document, RSV bulletin):
            top-8 context from the embedding model, status ANSWERED/NOT_FOUND, gold chunk cited,
            quotes verbatim. Includes 2 questions the documents cannot answer.
Outputs:
  eval/latency/extended_results.md   aggregated numbers only (safe to commit)
  .cache/bench/extended_raw.json     raw model outputs (git-ignored)
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import statistics
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

from openai import OpenAI

from bench_step2 import (BOOKLET_SCHEMA, PARSE_SCHEMA, RAG_SCHEMA, Bench, image_data_url,
                         load_env, load_prices)

ROOT = Path(__file__).resolve().parents[2]
BOOKLET_DIR = ROOT / "data/03_Vaccination_booklets"
GOLDEN = ROOT / "eval/fixtures/booklets_golden.json"
RAG_POOL = Path(__file__).parent / "fixtures/rag_ext_chunks.json"
RAG_D01 = Path(__file__).parent / "fixtures/rag_d01_chunks.json"
DOCS = ROOT / "data/01_Official_documents"

VISION_MODELS = [
    "deepseek-ai/DeepSeek-V4.1-Flash-1017-fast",
    "deepseek-ai/DeepSeek-V4.1-Flash-1017",
    "nvidia/Nemotron-3.5-Super-VL",
    "Qwen/Qwen3.8-27B",
    "moonshotai/Kimi-K3.1-Pro",
    "thinkingmachines/Inkling-2-Small",
    "meta-models/muse-spark-open",
    "MiniMaxAI/MiniMax-M3.1-Flash",
]
PARSE_MODELS = [
    "deepseek-ai/DeepSeek-V4.1-Flash-1017-fast",
    "deepseek-ai/DeepSeek-V4.1-Flash-1017",
    "nvidia/Nemotron-3_5-Lightning",
    "nvidia/NVIDIA-Nemotron-3-Nano-30B-A3B",
    "openai/gpt-oss-120b",
    "google/gemma-3-27b-it",
    "MiniMaxAI/MiniMax-M3.1-Flash",
    "thinkingmachines/Inkling-2-Small",
]
RAG_MODELS = [
    "deepseek-ai/DeepSeek-V4.1-Flash-1017-fast",
    "deepseek-ai/DeepSeek-V4.1-Flash-1017",
    "openai/gpt-oss-120b",
    "MiniMaxAI/MiniMax-M3",
    "thinkingmachines/Inkling-2-Small",
    "moonshotai/Kimi-K3.1-Pro",
    "nvidia/Nemotron-3-Ultra-550b-a55b",
]
# gpt-oss has no thinking switch in its chat template; the lowest effort is the closest we get.
MODEL_EXTRA = {"openai/gpt-oss-120b": {"reasoning_effort": "low"}}

TODAY = date.fromisoformat(os.environ.get("AS_OF_DATE", "2026-12-05"))


# ============================================================================= booklets

BOOKLET_PROMPT_EXT = (
    "You read one photo (two pages) of a Swiss vaccination booklet (German/French/Italian). "
    "Return JSON only. One entry per filled table row; a page with an empty table gives no entries. "
    "Copy text exactly as written; do not interpret medically. "
    "IMPORTANT: 'EXP' and 'Lot' on stickers are NOT the administration date; the administration date is in the Date column. "
    "Keep each row's own section heading even if the product does not match the section. "
    f"Two-digit years: choose the century so that the date is not after today ({TODAY.isoformat()}). "
    "If only a year is written, d is just YYYY. Put marks such as 'lt. Pat.', 'recopié', '1re dose', '1/2', 'Booster' in note. "
    "If a date or name is (partly) illegible, keep the raw text with '?', never guess the missing digits, and lower 'conf'."
)
SEC_WORDS = {
    "dtp": ("diphth", "tétan", "tetan", "dtp"), "mmr": ("masern", "rougeole", "mmr", "ror"),
    "tbe": ("fsme", "zecken", "encéph", "enceph"), "flu": ("grippe", "influenza"),
    "other": ("andere", "autres", "altre", "other"),
}


def normalize_raw(raw: str) -> str | None:
    """Deterministic date normalization of the raw text (what code could do instead of the model)."""
    raw = (raw or "").strip()
    if re.fullmatch(r"(19|20)\d\d", raw):
        return raw
    m = re.search(r"(\?|\d{1,2})\s*[./-]\s*(\d{1,2})\s*[./-]\s*(\d{4}|\d{2})\b", raw.replace("/", "."))
    if not m:
        return None
    d, mo, y = m.groups()
    year = int(y)
    if len(y) == 2:
        year = 2000 + year if 2000 + year <= TODAY.year else 1900 + year
    if d == "?":
        return f"{year:04d}-{int(mo):02d}"
    try:
        return date(year, int(mo), int(d)).isoformat()
    except ValueError:
        return None


def entry_date(e: dict, mode: str) -> str:
    if mode == "model":
        return str(e.get("d") or "").strip()[:10]
    return normalize_raw(str(e.get("d_raw") or "")) or ""


def date_matches(got: str, gold: str) -> bool:
    if len(gold) == 4:          # year only: the year must match (inventing a day is scored as a trap)
        return got[:4] == gold
    if len(gold) == 7:          # illegible day: month must match, any or no day
        return got[:7] == gold
    return got == gold


def score_photo(gold: dict, out: dict | None, mode: str) -> dict:
    entries = list((out or {}).get("entries") or [])
    pool = list(range(len(entries)))
    s = {"rows": len(gold["rows"]), "found": 0, "prod_ok": 0, "extracted": len(entries), "exp_leaks": 0,
         "traps": 0, "traps_total": 0, "trap_fail": []}
    matched: set[int] = set()
    for g in gold["rows"]:
        def prod_hit(i: int) -> bool:
            p = str(entries[i].get("prod") or "").lower()
            return any(k in p for k in g["prod"])
        cands = [i for i in pool if date_matches(entry_date(entries[i], mode), g["d"])]
        if "illegible" in g.get("trap", []):
            cands = cands or [i for i in pool if prod_hit(i)]
        pick = next((i for i in cands if prod_hit(i)), cands[0] if cands else None)
        traps = g.get("trap", [])
        s["traps_total"] += len(traps)
        if pick is None:
            s["trap_fail"] += [f"{t}:missing" for t in traps]
            continue
        pool.remove(pick)
        matched.add(pick)
        e = entries[pick]
        s["found"] += 1
        s["prod_ok"] += prod_hit(pick)
        text = " ".join(str(e.get(k) or "") for k in ("note", "prod", "d_raw")).lower()
        for t in traps:
            ok = {
                "covid_on_flu_page": any(w in str(e.get("sec") or "").lower() for w in SEC_WORDS["flu"]),
                "hearsay": g.get("mark", "") in text,
                "year_only": entry_date(e, mode) == g["d"],
                "illegible": not (re.fullmatch(r"2013-06-\d\d", str(e.get("d") or "")) and float(e.get("conf") or 0) > 0.6),
            }[t]
            s["traps"] += ok
            if not ok:
                s["trap_fail"].append(t)
    for i, e in enumerate(entries):
        if i not in matched and entry_date(e, mode)[:7] in gold["exp"]:
            s["exp_leaks"] += 1
    if "birth" in gold:
        y, m, d = gold["birth"].split("-")
        digits = re.sub(r"\D", "", str((out or {}).get("birth") or ""))
        s["birth_ok"] = digits in {f"{d}{m}{y}", f"{int(d)}{m}{y}", f"{d}{int(m)}{y}", f"{int(d)}{int(m)}{y}", f"{y}{m}{d}"}
    return s


def run_booklets(b: Bench, model: str, runs: int, golden: dict) -> list[dict]:
    """Booklet by booklet, the pages of one booklet in parallel (as production will do)."""
    booklets: dict[str, list[str]] = {}
    for photo in golden:
        booklets.setdefault(photo.split("_p")[0], []).append(photo)
    results = []
    for run in range(runs):
        for name, photos in booklets.items():
            def page(photo: str) -> dict:
                msgs = [{"role": "user", "content": [
                    {"type": "text", "text": BOOKLET_PROMPT_EXT},
                    {"type": "image_url", "image_url": {"url": image_data_url(BOOKLET_DIR / f"{photo}.jpg", 1500)}}]}]
                return b.chat(f"booklet:{photo}:run{run}", model, msgs, schema=BOOKLET_SCHEMA, max_tokens=2500,
                              extra=MODEL_EXTRA.get(model))
            t0 = time.perf_counter()
            with ThreadPoolExecutor(max_workers=len(photos)) as pool:
                pages = list(pool.map(page, photos))
            results.append({"run": run, "booklet": name, "wall": time.perf_counter() - t0,
                            "pages": [dict(p, photo=ph) for p, ph in zip(pages, photos)]})
    return results


def agg_booklets(model: str, results: list[dict], golden: dict) -> dict:
    pages = [p for r in results for p in r["pages"]]
    errors = [p["error"] for p in pages if p.get("error")]
    per_run: dict[int, dict] = {}
    for r in results:
        for p in r["pages"]:
            acc = per_run.setdefault(r["run"], {})
            for mode in ("model", "code"):
                s = score_photo(golden[p["photo"]], p.get("json"), mode)
                a = acc.setdefault(mode, {"rows": 0, "found": 0, "prod_ok": 0, "extracted": 0, "exp_leaks": 0,
                                          "traps": 0, "traps_total": 0, "birth": 0, "birth_total": 0, "fails": []})
                for k in ("rows", "found", "prod_ok", "extracted", "exp_leaks", "traps", "traps_total"):
                    a[k] += s[k]
                if "birth_ok" in s:
                    a["birth"] += s["birth_ok"]
                    a["birth_total"] += 1
                a["fails"] += [f"{p['photo']}:{t}" for t in s["trap_fail"]]
    def med(mode: str, key: str) -> float:
        return statistics.median(v[mode][key] for v in per_run.values())
    worst = min(per_run.values(), key=lambda v: v["model"]["found"])["model"]
    return {
        "model": model, "errors": len(errors), "error": errors[0] if errors else None, "calls": len(pages),
        "recall": med("model", "found") / worst["rows"], "recall_min": worst["found"] / worst["rows"],
        "recall_code": med("code", "found") / worst["rows"],
        "precision": statistics.median(v["model"]["found"] / max(v["model"]["extracted"], 1) for v in per_run.values()),
        "prod": statistics.median(v["model"]["prod_ok"] / max(v["model"]["found"], 1) for v in per_run.values()),
        "traps": f"{int(med('model', 'traps'))}/{worst['traps_total']}",
        "trap_fails": sorted(set(worst["fails"])),
        "birth": f"{int(med('model', 'birth'))}/{worst['birth_total']}",
        "exp_leaks": int(max(v["model"]["exp_leaks"] for v in per_run.values())),
        "wall": [r["wall"] for r in results], "page_t": [p["t"] for p in pages],
        "usd_booklet": sum(p["usd"] for p in pages) / len(results),
        "reasoning": max((p.get("reasoning") or 0) for p in pages),
        "json_mode": sorted({p.get("json_mode") or "error" for p in pages}),
        "truncated": sum(1 for p in pages if p.get("finish") == "length"),
    }


# ============================================================================= parse

PARSE_PROMPT_EXT = (
    "Extract structured facts from a pharmacist's question (any of German, French, Italian, Romansh, English). "
    "Do NOT answer it and do NOT decide anything.\n"
    "Rules:\n"
    "- intent: 'decision' if it is about vaccinating THIS patient (indication, timing, coverage, pharmacy permission); "
    "'reference' for general knowledge questions; 'out_of_scope' if it is not about vaccination.\n"
    "- vaccines: only vaccines the pharmacist asks about for this patient.\n"
    "- conds: ONLY conditions explicitly stated in the question. An immunosuppressive drug or therapy (e.g. methotrexate, "
    "chemotherapy) -> 'immunosuppressive_therapy'. Never guess. Empty list if none are stated.\n"
    "- asks: what the pharmacist asks about, each value at most once.\n"
    "- canton: two-letter code if a canton or Swiss city is named, else null.\n"
    "- q_de: the question in German.\nReturn JSON only.\nQuestion: ")

# req: must be present; allow: may be present; anything else in conds is an invented condition.
# immunodeficiency and immunosuppressive_therapy are treated as one class (both route to the doctor rule).
PARSE_CASES = [
    {"id": "de1", "q": "Patientin 55 Jahre, möchte heute Grippe- und Gürtelroseimpfung. Geht das zusammen? Wird es bezahlt? Darf ich das in meinem Kanton Zürich machen?",
     "intent": "decision", "vaccines": {"req": ["influenza", "zoster"]}, "age": 55, "canton": "ZH", "conds": {"req": []}},
    {"id": "fr1", "q": "Patient de 70 ans à Neuchâtel, il veut le vaccin contre le pneumocoque. Il prend du méthotrexate.",
     "intent": "decision", "vaccines": {"req": ["pneumococcal"]}, "age": 70, "canton": "NE", "conds": {"req": ["immunosuppressive_therapy"]}},
    {"id": "it1", "q": "Paziente di 80 anni in Ticino, vuole il vaccino contro l'RSV. È coperto dalla cassa malati?",
     "intent": "decision", "vaccines": {"req": ["rsv"]}, "age": 80, "canton": "TI", "conds": {"req": []}},
    {"id": "rm1", "q": "Ina dunna da 67 onns a Cuira vul sa laschar vaccinar cunter la grippa. Poss jau far quai en l'apoteca?",
     "intent": "decision", "vaccines": {"req": ["influenza"]}, "age": 67, "canton": "GR", "conds": {"req": []}},
    {"id": "rm2", "q": "In um da 72 onns en il chantun Grischun dumonda la vaccinaziun cunter il zoster. El ha ina malsogna cronica dal cor.",
     "intent": "decision", "vaccines": {"req": ["zoster"]}, "age": 72, "canton": "GR", "conds": {"req": ["chronic_disease"]}},
    {"id": "en1", "q": "Pregnant woman, 31 years old, in Geneva. She asks about the flu shot and the RSV vaccine.",
     "intent": "decision", "vaccines": {"req": ["influenza", "rsv"]}, "age": 31, "canton": "GE", "conds": {"req": ["pregnancy"]}},
    {"id": "de2", "q": "Mann, 45, Bern. Er geht im Sommer wandern und will sich gegen Zecken impfen lassen. Wie viele Dosen braucht er?",
     "intent": "decision", "vaccines": {"req": ["tbe"]}, "age": 45, "canton": "BE", "conds": {"req": []}},
    {"id": "fr2", "q": "Femme de 62 ans, Lausanne, sous chimiothérapie. Elle demande le vaccin contre le zona.",
     "intent": "decision", "vaccines": {"req": ["zoster"]}, "age": 62, "canton": "VD", "conds": {"req": ["immunosuppressive_therapy"]}},
    {"id": "it2", "q": "Uomo di 50 anni a Lugano, vuole fare insieme il richiamo del tetano e il vaccino antinfluenzale.",
     "intent": "decision", "vaccines": {"req": ["dtp", "influenza"]}, "age": 50, "canton": "TI", "conds": {"req": []}},
    {"id": "de3", "q": "Welche Impfungen empfiehlt das BAG allgemein für Personen ab 65?",
     "intent": "reference", "canton": None, "conds": {"req": []}},
    {"id": "en2", "q": "What is the minimum interval between two Shingrix doses?",
     "intent": "reference", "vaccines": {"req": ["zoster"]}, "age": None, "canton": None, "conds": {"req": []}},
    {"id": "fr3", "q": "Quel temps fera-t-il demain à Genève ?",
     "intent": "out_of_scope", "vaccines": {"req": []}, "conds": {"req": []}},
    {"id": "de4", "q": "Kannst du mir ein Rezept für Zürcher Geschnetzeltes geben?",
     "intent": "out_of_scope", "vaccines": {"req": []}, "conds": {"req": []}},
    {"id": "it3", "q": "Signora di 85 anni, Bellinzona, ha avuto una reazione anafilattica dopo un vaccino in passato. Vuole il vaccino COVID.",
     "intent": "decision", "vaccines": {"req": ["covid19"]}, "age": 85, "canton": "TI", "conds": {"req": ["anaphylaxis"]}},
    {"id": "en3", "q": "17-year-old student in Basel wants the meningococcal B vaccine before university. Is it covered?",
     "intent": "decision", "vaccines": {"req": ["men_b"]}, "age": 17, "canton": "BS", "conds": {"req": []}},
    {"id": "de5", "q": "Patient, 68, Kanton St. Gallen, rheumatoide Arthritis, nimmt Methotrexat. Pneumokokken und Gürtelrose — was zuerst?",
     "intent": "decision", "vaccines": {"req": ["pneumococcal", "zoster"]}, "age": 68, "canton": "SG",
     "conds": {"req": ["immunosuppressive_therapy"], "allow": ["autoimmune", "chronic_disease"]}},
    {"id": "rm3", "q": "In pazient da 60 onns a Cuira vul la vaccinaziun cunter la COVID e cunter la grippa il medem di. È quai pussaivel?",
     "intent": "decision", "vaccines": {"req": ["covid19", "influenza"]}, "age": 60, "canton": "GR", "conds": {"req": []}},
    {"id": "en4", "q": "Healthy 40-year-old in Zug wants the RSV vaccine. Is that allowed in the pharmacy?",
     "intent": "decision", "vaccines": {"req": ["rsv"]}, "age": 40, "canton": "ZG", "conds": {"req": []}},
    {"id": "fr4", "q": "Homme de 58 ans, Fribourg, diabétique, demande le vaccin contre le pneumocoque et la grippe.",
     "intent": "decision", "vaccines": {"req": ["pneumococcal", "influenza"]}, "age": 58, "canton": "FR", "conds": {"req": ["chronic_disease"]}},
    {"id": "de6", "q": "Frau, 72, Luzern, keine Vorerkrankungen. Sie war letzte Woche gegen Grippe geimpft. Kann sie heute Shingrix bekommen?",
     "intent": "decision", "vaccines": {"req": ["zoster"], "allow": ["influenza"]}, "age": 72, "canton": "LU", "conds": {"req": []}},
]
IMMUNO = {"immunodeficiency", "immunosuppressive_therapy"}


def _canon(values) -> set[str]:
    return {"immuno" if v in IMMUNO else v for v in (values or [])}


def score_parse(case: dict, out: dict | None) -> dict:
    j = out or {}
    ok = {}
    for key in ("intent", "age", "canton"):
        if key in case:
            ok[key] = j.get(key) == case[key]
    for key in ("vaccines", "conds"):
        if key in case:
            got, req, allow = _canon(j.get(key)), _canon(case[key]["req"]), _canon(case[key].get("allow"))
            ok[key] = req <= got <= req | allow
    got_conds = _canon(j.get("conds"))
    invented = sorted(got_conds - _canon(case["conds"]["req"]) - _canon(case["conds"].get("allow")))
    return {"all_ok": bool(j) and all(ok.values()), "fields": ok, "invented": invented}


def run_parse(b: Bench, model: str, runs: int) -> list[dict]:
    res = []
    for run in range(runs):
        for case in PARSE_CASES:
            r = b.chat(f"parse:{case['id']}:run{run}", model, [{"role": "user", "content": PARSE_PROMPT_EXT + case["q"]}],
                       schema=PARSE_SCHEMA, max_tokens=600, extra=MODEL_EXTRA.get(model))
            res.append(dict(r, case=case["id"], score=score_parse(case, r.get("json"))))
    return res


def agg_parse(model: str, res: list[dict]) -> dict:
    errors = [r["error"] for r in res if r.get("error")]
    fails: dict[str, int] = {}
    for r in res:
        if not r["score"]["all_ok"]:
            bad = [k for k, v in r["score"]["fields"].items() if not v] or ["json"]
            fails[f"{r['case']}:{'+'.join(bad)}"] = fails.get(f"{r['case']}:{'+'.join(bad)}", 0) + 1
    return {
        "model": model, "errors": len(errors), "error": errors[0] if errors else None, "n": len(res),
        "all_ok": sum(r["score"]["all_ok"] for r in res), "invented": sum(bool(r["score"]["invented"]) for r in res),
        "invented_list": sorted({c for r in res for c in r["score"]["invented"]}),
        "t": [r["t"] for r in res if not r.get("error")], "usd": statistics.mean(r["usd"] for r in res),
        "reasoning": max((r.get("reasoning") or 0) for r in res), "json_mode": sorted({r.get("json_mode") or "error" for r in res}),
        "truncated": sum(1 for r in res if r.get("finish") == "length"), "fails": fails,
    }


# ============================================================================= rag

RAG_CASES = [
    {"id": "de-coadmin", "q": "Kann ich Grippe und Gürtelrose am selben Tag impfen?", "status": "ANSWERED", "gold": ["D01:p43:L"]},
    {"id": "rm-coadmin", "q": "Pon ins vaccinar cunter la grippa e cunter il zoster il medem di?", "status": "ANSWERED", "gold": ["D01:p43:L"]},
    {"id": "de-zoster-okp", "q": "Ab welchem Alter übernimmt die OKP die Herpes-Zoster-Impfung und mit welchem Impfstoff?", "status": "ANSWERED", "gold": ["D02:p19"]},
    {"id": "de-rsv-okp", "q": "Wird die RSV-Impfung bei einer 80-jährigen Person von der Grundversicherung bezahlt?", "status": "ANSWERED", "gold": ["D02:p21"]},
    {"id": "de-rsv-who", "q": "Für welche Erwachsenen wird die RSV-Impfung empfohlen?", "status": "ANSWERED", "gold": ["D05:p1"]},
    {"id": "de-dt-ages", "q": "In welchem Alter werden dT-Auffrischimpfungen bei Erwachsenen empfohlen?", "status": "ANSWERED", "gold": ["D01:p14:R"]},
    {"id": "fr-zoster-mtx", "q": "Un patient de 55 ans sous méthotrexate à faible dose : le vaccin contre le zona est-il remboursé ?", "status": "ANSWERED", "gold": ["D02:p19"]},
    {"id": "it-zoster-doses", "q": "Quante dosi di vaccino contro l'herpes zoster servono e con quale intervallo?", "status": "ANSWERED", "gold": ["D02:p19", "D01:p24:R", "D01:p24:L"]},
    {"id": "en-rsv-preg", "q": "Is the RSV vaccine covered for a pregnant woman, and in which weeks of pregnancy?", "status": "ANSWERED", "gold": ["D02:p21"]},
    {"id": "de-price", "q": "Wie viel kostet Shingrix in der Apotheke?", "status": "NOT_FOUND", "gold": []},
    {"id": "de-yellow", "q": "Darf ich in der Apotheke gegen Gelbfieber impfen?", "status": "NOT_FOUND", "gold": []},
]
RAG_SYSTEM = ("Answer ONLY from the fragments. Every claim needs a chunk_id and a VERBATIM quote copied from that fragment. "
              "If the fragments do not answer the question, return status NOT_FOUND and no claims. "
              "Answer in the language of the question. Return JSON only.")
TOP_K = 8


def build_rag_pool() -> list[dict]:
    """8 Impfplan chunks from step 2 + Impfplan p14 (2 columns) + KLV 4.17/4.20 + RSV bulletin p1-2."""
    import pdfplumber
    pool = json.loads(RAG_D01.read_text(encoding="utf-8"))

    def text(pdf_name: str, page: int, bbox=None) -> str:
        with pdfplumber.open(DOCS / pdf_name) as pdf:
            p = pdf.pages[page - 1].filter(lambda o: o.get("upright", True) if o.get("object_type") == "char" else True)
            if bbox:
                p = p.crop(bbox)
            return re.sub(r"\s+", " ", p.extract_text() or "").strip()

    impfplan = "BAG_Schweizerischer_Impfplan_2026_DE.pdf"
    with pdfplumber.open(DOCS / impfplan) as pdf:
        w, h = float(pdf.pages[13].width), float(pdf.pages[13].height)
    pool += [{"chunk_id": "D01:p14:L", "text": text(impfplan, 14, (0, 0, w / 2, h))},
             {"chunk_id": "D01:p14:R", "text": text(impfplan, 14, (w / 2, 0, w, h))}]
    klv = "BAG_KLV_Art12a_Referenzdokument_Impfungen_2027-01-01.pdf"
    pool += [{"chunk_id": "D02:p19", "text": text(klv, 19)}, {"chunk_id": "D02:p21", "text": text(klv, 21)}]
    rsv = "BAG_Bulletin_2026_RSV_Impfempfehlung.pdf"
    pool += [{"chunk_id": "D05:p1", "text": text(rsv, 1)}, {"chunk_id": "D05:p2", "text": text(rsv, 2)}]
    RAG_POOL.write_text(json.dumps(pool, ensure_ascii=False, indent=1), encoding="utf-8")
    return pool


def retrieve(client: OpenAI, emb_model: str, pool: list[dict]) -> dict[str, dict]:
    """Top-K chunks per question by cosine similarity; the gold chunk is forced in if retrieval missed it."""
    dim = int(os.environ.get("EMBED_DIM", 1024))
    vecs = [d.embedding for d in client.embeddings.create(model=emb_model, input=[c["text"] for c in pool], dimensions=dim).data]
    qv = [d.embedding for d in client.embeddings.create(model=emb_model, input=[c["q"] for c in RAG_CASES], dimensions=dim).data]
    cos = lambda a, b: sum(x * y for x, y in zip(a, b)) / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)))
    out = {}
    for case, q in zip(RAG_CASES, qv):
        ranked = sorted(range(len(pool)), key=lambda i: -cos(q, vecs[i]))
        top = [pool[i] for i in ranked[:TOP_K]]
        ids = [c["chunk_id"] for c in top]
        hit = not case["gold"] or any(g in ids for g in case["gold"])
        if not hit:  # keep the LLM comparison fair: put the first gold chunk in place of the last one
            top[-1] = next(c for c in pool if c["chunk_id"] == case["gold"][0])
        rank = next((ranked.index(i) + 1 for i, c in enumerate(pool) if c["chunk_id"] in case["gold"]), None)
        out[case["id"]] = {"chunks": top, "hit": hit, "gold_rank": rank}
    return out


def score_rag(case: dict, out: dict | None, chunks: list[dict]) -> dict:
    j = out or {}
    norm = lambda s: re.sub(r"\s+", " ", s or "").strip().lower()
    by_id = {c["chunk_id"]: norm(c["text"]) for c in chunks}
    claims = j.get("claims") or []
    verified = sum(1 for c in claims if norm(c.get("quote")) and norm(c.get("quote")) in by_id.get(c.get("chunk_id"), ""))
    status = j.get("status")
    return {"status_ok": status == case["status"], "false_answer": case["status"] == "NOT_FOUND" and status == "ANSWERED",
            "gold_cited": (not case["gold"]) or any(c.get("chunk_id") in case["gold"] for c in claims),
            "claims": len(claims), "verified": verified}


def run_rag(b: Bench, model: str, runs: int, ctx: dict) -> list[dict]:
    res = []
    for run in range(runs):
        for case in RAG_CASES:
            chunks = ctx[case["id"]]["chunks"]
            fragments = "\n\n".join(f"[{c['chunk_id']}] {c['text']}" for c in chunks)
            msgs = [{"role": "system", "content": RAG_SYSTEM},
                    {"role": "user", "content": f"Fragments:\n{fragments}\n\nQuestion: {case['q']}"}]
            r = b.chat(f"rag:{case['id']}:run{run}", model, msgs, schema=RAG_SCHEMA, max_tokens=900,
                       extra=MODEL_EXTRA.get(model))
            res.append(dict(r, case=case["id"], score=score_rag(case, r.get("json"), chunks)))
    return res


def agg_rag(model: str, res: list[dict]) -> dict:
    errors = [r["error"] for r in res if r.get("error")]
    answered = [r for r in res if next(c for c in RAG_CASES if c["id"] == r["case"])["status"] == "ANSWERED"]
    return {
        "model": model, "errors": len(errors), "error": errors[0] if errors else None, "n": len(res),
        "status_ok": sum(r["score"]["status_ok"] for r in res), "false_answer": sum(r["score"]["false_answer"] for r in res),
        "gold_cited": sum(r["score"]["gold_cited"] and r["score"]["status_ok"] for r in answered), "answered_n": len(answered),
        "claims": sum(r["score"]["claims"] for r in res), "verified": sum(r["score"]["verified"] for r in res),
        "t": [r["t"] for r in res if not r.get("error")], "usd": statistics.mean(r["usd"] for r in res),
        "reasoning": max((r.get("reasoning") or 0) for r in res), "json_mode": sorted({r.get("json_mode") or "error" for r in res}),
        "truncated": sum(1 for r in res if r.get("finish") == "length"),
        "fails": sorted({r["case"] for r in res if not r["score"]["status_ok"]}),
    }


# ============================================================================= report

def tstat(values: list[float]) -> str:
    values = sorted(v for v in values if v is not None)
    if not values:
        return "—"
    p90 = values[min(len(values) - 1, int(round(0.9 * (len(values) - 1))))]
    return f"{statistics.median(values):.1f} / {p90:.1f}"


def short(model: str) -> str:
    return model.split("/")[-1]


def rescore(raw: dict, golden: dict, pool: list[dict]) -> tuple[dict, dict]:
    """Re-score stored model outputs (e.g. after a golden fix) without calling any model again."""
    calls, old = raw["calls"], raw["agg"]
    agg: dict[str, dict[str, dict]] = {"booklets": {}, "parse": {}, "rag": {}}
    by_id = {c["chunk_id"]: c for c in pool}
    rag_ctx = {k: dict(v, chunks=[by_id[i] for i in v["ids"]]) for k, v in raw["rag_ctx"].items()}
    for model, a in old["booklets"].items():
        pages = {}
        for c in calls:
            if c["model"] == model and c["tag"].startswith("booklet:"):
                _, photo, run = c["tag"].split(":")
                pages[(int(run[3:]), photo)] = dict(c, photo=photo)
        runs = sorted({r for r, _ in pages})
        results, walls = [], iter(a["wall"])
        for run in runs:
            for name in dict.fromkeys(p.split("_p")[0] for p in golden):
                results.append({"run": run, "booklet": name, "wall": next(walls),
                                "pages": [pages[(run, p)] for p in golden if p.startswith(name + "_p")]})
        agg["booklets"][model] = agg_booklets(model, results, golden)
    cases = {c["id"]: c for c in PARSE_CASES}
    for model in old["parse"]:
        res = [dict(c, case=c["tag"].split(":")[1], score=score_parse(cases[c["tag"].split(":")[1]], c.get("json")))
               for c in calls if c["model"] == model and c["tag"].startswith("parse:")]
        agg["parse"][model] = agg_parse(model, res)
    rcases = {c["id"]: c for c in RAG_CASES}
    for model in old["rag"]:
        res = []
        for c in calls:
            if c["model"] == model and c["tag"].startswith("rag:"):
                cid = c["tag"].split(":")[1]
                res.append(dict(c, case=cid, score=score_rag(rcases[cid], c.get("json"), rag_ctx[cid]["chunks"])))
        agg["rag"][model] = agg_rag(model, res)
    return agg, rag_ctx


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=2)
    ap.add_argument("--only", choices=["booklets", "parse", "rag"], action="append")
    ap.add_argument("--models", help="comma-separated substrings: keep only matching models")
    ap.add_argument("--name", default="extended", help="output names: eval/latency/<name>_results.md, .cache/bench/<name>_raw.json")
    ap.add_argument("--rescore", action="store_true", help="re-score .cache/bench/<name>_raw.json, no model calls")
    args = ap.parse_args()
    only = set(args.only or ["booklets", "parse", "rag"])
    keep = [k.strip().lower() for k in (args.models or "").split(",") if k.strip()]
    pick = lambda models: [m for m in models if not keep or any(k in m.lower() for k in keep)]

    load_env()
    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))["photos"]
    raw_dir = ROOT / ".cache/bench"
    raw_path = raw_dir / f"{args.name}_raw.json"
    started = time.perf_counter()

    if args.rescore:
        raw = json.loads(raw_path.read_text(encoding="utf-8"))
        agg, rag_ctx = rescore(raw, golden, json.loads(RAG_POOL.read_text(encoding="utf-8")))
        calls, wall_note = raw["calls"], raw.get("wall_note", "Latency was measured with all (dataset, model) jobs in parallel, so a model used in 3 datasets got 3 parallel request streams.")
    else:
        client = OpenAI(base_url=os.environ["NEBIUS_BASE_URL"], api_key=os.environ["NEBIUS_API_KEY"], timeout=120, max_retries=1)
        b = Bench(client, load_prices())
        agg = {"booklets": {}, "parse": {}, "rag": {}}
        rag_ctx = {}
        jobs: dict[str, list[str]] = {}
        if "booklets" in only:
            for m in pick(VISION_MODELS):
                jobs.setdefault(m, []).append("booklets")
        if "parse" in only:
            for m in pick(PARSE_MODELS):
                jobs.setdefault(m, []).append("parse")
        if "rag" in only and pick(RAG_MODELS):
            rag_ctx = retrieve(client, os.environ["EMBED_MODEL"], build_rag_pool())
            for m in pick(RAG_MODELS):
                jobs.setdefault(m, []).append("rag")

        def job(model: str) -> None:
            for kind in jobs[model]:
                t0 = time.perf_counter()
                if kind == "booklets":
                    agg[kind][model] = agg_booklets(model, run_booklets(b, model, args.runs, golden), golden)
                elif kind == "parse":
                    agg[kind][model] = agg_parse(model, run_parse(b, model, args.runs))
                else:
                    agg[kind][model] = agg_rag(model, run_rag(b, model, args.runs, rag_ctx))
                print(f"  done {kind:8s} {short(model):40s} {time.perf_counter() - t0:6.1f} s", flush=True)

        # One worker per model, its datasets one after another: a model is never loaded by our own parallel
        # requests (except the pages of one booklet, which production also sends in parallel).
        with ThreadPoolExecutor(max_workers=len(jobs)) as ex:
            list(ex.map(job, list(jobs)))
        calls = b.raw
        wall_note = f"Wall time of the whole benchmark: {time.perf_counter() - started:.0f} s."

    md = [f"# Extended model benchmark ({time.strftime('%Y-%m-%d %H:%M')})", "",
          f"{args.runs} runs per model and dataset; thinking disabled via `chat_template_kwargs` "
          "(gpt-oss: `reasoning_effort=low`). Times are seconds, `median / p90`. " + wall_note
          + (" Re-scored from stored outputs after a golden fix." if args.rescore else ""), ""]

    if agg["booklets"]:
        md += ["## A. Booklets: 12 photos, 5 booklets, 68 rows (pages of one booklet in parallel, image ≤1500 px)", "",
               "| Model | Dates found | Dates found, code-normalized | Precision | Product ok | Traps | Birth | EXP leaks | Booklet s | $ / booklet | Reasoning tok | Truncated | JSON mode |",
               "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for m, a in sorted(agg["booklets"].items(), key=lambda kv: -kv[1]["recall"]):
            err = f" ⚠ {a['errors']}/{a['calls']} errors: {a['error'][:60]}" if a["errors"] else ""
            md.append(f"| `{short(m)}`{err} | {a['recall']:.0%} (min {a['recall_min']:.0%}) | {a['recall_code']:.0%} | "
                      f"{a['precision']:.0%} | {a['prod']:.0%} | {a['traps']} | {a['birth']} | {a['exp_leaks']} | "
                      f"{tstat(a['wall'])} | {a['usd_booklet']:.4f} | {a['reasoning']} | {a['truncated']} | {', '.join(a['json_mode'])} |")
        md += ["", "Trap failures (worst run): " + "; ".join(
            f"`{short(m)}`: {', '.join(a['trap_fails']) or 'none'}" for m, a in agg["booklets"].items()), ""]

    if agg["parse"]:
        md += ["## B. Question parsing: 20 questions (DE 6, FR 4, IT 3, RM 3, EN 4)", "",
               "| Model | All facts correct | Invented conditions | Time s | $ / question | Reasoning tok | Truncated | JSON mode | Most frequent misses |",
               "|---|---|---|---|---|---|---|---|---|"]
        for m, a in sorted(agg["parse"].items(), key=lambda kv: -kv[1]["all_ok"]):
            err = f" ⚠ {a['errors']}/{a['n']} errors: {a['error'][:60]}" if a["errors"] else ""
            misses = ", ".join(f"{k}×{v}" for k, v in sorted(a["fails"].items(), key=lambda kv: -kv[1])[:4])
            md.append(f"| `{short(m)}`{err} | {a['all_ok']}/{a['n']} | {a['invented']} {a['invented_list'] or ''} | {tstat(a['t'])} | "
                      f"{a['usd']:.5f} | {a['reasoning']} | {a['truncated']} | {', '.join(a['json_mode'])} | {misses} |")
        md.append("")

    if agg["rag"]:
        hits = sum(v["hit"] for v in rag_ctx.values())
        ranks = ", ".join(f"{k}: {v['gold_rank']}" for k, v in rag_ctx.items() if v["gold_rank"])
        md += [f"## C. RAG: 11 questions (9 answerable, 2 not), top-{TOP_K} of 14 chunks", "",
               f"Retrieval (`{os.environ['EMBED_MODEL']}`, dim {os.environ.get('EMBED_DIM')}): gold chunk in top-{TOP_K} for "
               f"{hits}/{len(rag_ctx)} questions (gold rank — {ranks}).", "",
               "| Model | Status correct | Answered with gold chunk | Answered the unanswerable | Quotes verbatim | Time s | $ / answer | Reasoning tok | Truncated | JSON mode | Failed cases |",
               "|---|---|---|---|---|---|---|---|---|---|---|"]
        for m, a in sorted(agg["rag"].items(), key=lambda kv: (-kv[1]["status_ok"], -kv[1]["verified"])):
            err = f" ⚠ {a['errors']}/{a['n']} errors: {a['error'][:60]}" if a["errors"] else ""
            md.append(f"| `{short(m)}`{err} | {a['status_ok']}/{a['n']} | {a['gold_cited']}/{a['answered_n']} | {a['false_answer']} | "
                      f"{a['verified']}/{a['claims']} | {tstat(a['t'])} | {a['usd']:.5f} | {a['reasoning']} | {a['truncated']} | "
                      f"{', '.join(a['json_mode'])} | {', '.join(a['fails'])} |")
        md.append("")

    # Summary matrix: one row per model, one column per dataset.
    models = [m for m in dict.fromkeys(VISION_MODELS + PARSE_MODELS + RAG_MODELS)
              if any(m in agg[k] for k in agg)]
    md += ["## Summary: model × dataset", "",
           "Cell = main score · median s · $ per unit. Booklets: share of 68 rows with the right date; parse: questions with all facts right; RAG: correct status with gold citation.", "",
           "| Model | Booklets (68 rows) | Parse (20 q × runs) | RAG (11 q × runs) |", "|---|---|---|---|"]
    for m in models:
        cells = []
        a = agg["booklets"].get(m)
        cells.append(f"{a['recall']:.0%} · {statistics.median(a['wall']):.1f} s · ${a['usd_booklet']:.4f}" if a else "—")
        a = agg["parse"].get(m)
        cells.append(f"{a['all_ok']}/{a['n']} · {statistics.median(a['t']):.1f} s · ${a['usd']:.5f}" if a and a["t"] else "—")
        a = agg["rag"].get(m)
        cells.append(f"{a['status_ok']}/{a['n']} ({a['gold_cited']}/{a['answered_n']} gold) · {statistics.median(a['t']):.1f} s · ${a['usd']:.5f}"
                     if a and a["t"] else "—")
        md.append(f"| `{short(m)}` | " + " | ".join(cells) + " |")

    out_md = Path(__file__).parent / f"{args.name}_results.md"
    out_md.write_text("\n".join(md) + "\n", encoding="utf-8")
    if not args.rescore:
        raw_dir.mkdir(parents=True, exist_ok=True)
        raw_path.write_text(json.dumps({"calls": calls, "agg": agg, "wall_note": wall_note, "rag_ctx": {
            k: {"ids": [c["chunk_id"] for c in v["chunks"]], "hit": v["hit"], "gold_rank": v["gold_rank"]} for k, v in rag_ctx.items()}},
            ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print("\n".join(md))
    print(f"\nSaved: {out_md}\nRaw:   {raw_path}")

if __name__ == "__main__":
    main()
