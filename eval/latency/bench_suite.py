"""Full model test suite: robustness, 5 languages, data-generated questions, full-KB RAG, end-to-end budget.

Run from the repo root:
    .venv/bin/python eval/latency/bench_suite.py                 # everything (about 10 min, about $4)
    .venv/bin/python eval/latency/bench_suite.py --only parse    # one part: vision | parse | rag | e2e
Needs: openai, pillow, pdfplumber. Reads .env; never prints the API key.

Parts:
  vision  12 booklet photos x 5 image conditions (original, small 1000 px, rotated 7°, blurry + JPEG q35, dark)
          against eval/fixtures/booklets_golden.json (68 rows).
  parse   (a) eval/fixtures/counter_cases.json: 17 counter situations of PLAN 12.2 x DE/FR/IT/RM/EN,
              one expected parse per situation -> accuracy and language invariance;
          (b) 60 questions generated from the cantonal snapshot (rules/cantons.json): random canton town,
              vaccine wording per language, age -> canton/vaccine/age recognition.
  rag     every page (D01: every column) of the 5 official PDFs as chunks (~140); 11 hand questions,
          30 questions written by an independent model (GLM-5.4) from random chunks, 6 more unanswerable ones.
          Retrieval recall@k for the question, its German translation and both fused (RRF);
          then answers from the top 8: status, gold chunk cited with a verbatim quote, all quotes verbatim.
  e2e     20 simulated clients, 5 at a time, with the chosen models: booklet + 2 questions + 1 RAG answer.
Outputs:
  eval/latency/suite_results.md        aggregated numbers only (safe to commit)
  .cache/bench/suite_raw.json          raw model outputs (git-ignored)
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import math
import os
import random
import re
import statistics
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from functools import cache
from pathlib import Path

from openai import OpenAI
from PIL import Image, ImageEnhance, ImageFilter

import bench_extended as be
from bench_step2 import BOOKLET_SCHEMA, PARSE_SCHEMA, RAG_SCHEMA, Bench, load_env, load_prices

ROOT = Path(__file__).resolve().parents[2]
FIX = ROOT / "eval/fixtures"
KB_POOL = Path(__file__).parent / "fixtures/rag_kb_chunks.json"
GEN_QUESTIONS = Path(__file__).parent / "fixtures/rag_generated_questions.json"
CANTONS_REF = "origin/feat/oleg:services/api/rules/cantons.json"  # until feat/oleg is merged into main

VISION_MODELS = ["nvidia/Nemotron-3.5-Super-VL", "Qwen/Qwen3.8-27B",
                 "deepseek-ai/DeepSeek-V4.1-Flash-1017-fast", "moonshotai/Kimi-K3.1-Pro"]
PARSE_MODELS = ["deepseek-ai/DeepSeek-V4.1-Flash-1017-fast", "deepseek-ai/DeepSeek-V4.1-Flash-1017",
                "Qwen/Qwen3.8-27B", "nvidia/Nemotron-3.5-Super-VL", "google/gemma-3-27b-it",
                "openai/gpt-oss-120b", "thinkingmachines/Inkling-2-Small", "MiniMaxAI/MiniMax-M3.1-Flash"]
RAG_MODELS = ["deepseek-ai/DeepSeek-V4.1-Flash-1017-fast", "deepseek-ai/DeepSeek-V4.1-Flash-1017",
              "Qwen/Qwen3.8-27B", "nvidia/Nemotron-3.5-Super-VL", "moonshotai/Kimi-K3.1-Pro",
              "openai/gpt-oss-120b", "thinkingmachines/Inkling-2-Small"]
GENERATOR = "zai-org/GLM-5.4"  # writes RAG test questions; deliberately not one of the tested models
E2E_VISION = "nvidia/Nemotron-3.5-Super-VL"
# Text model candidates for the end-to-end budget, each measured separately (the -fast endpoint was overloaded).
E2E_TEXT = ["deepseek-ai/DeepSeek-V4.1-Flash-1017-fast", "deepseek-ai/DeepSeek-V4.1-Flash-1017", "Qwen/Qwen3.8-27B"]
TRANSLATOR = "deepseek-ai/DeepSeek-V4.1-Flash-1017"  # writes q_de for the retrieval test; not itself under test
RETRY_ON = ("HTTP 429", "HTTP 500", "HTTP 502", "HTTP 503", "HTTP 504", "HTTP 529")
PER_MODEL_CONCURRENCY = 4  # parse and RAG calls of one model in flight at once (a busy pharmacy chain)
LANGS = ["de", "fr", "it", "rm", "en"]
TOP_K = 8


class RetryBench(Bench):
    """Bench that retries overloaded/5xx responses twice, as production will. The reported time is the
    total the pharmacist waits (failed attempts included); every failed attempt stays in `raw` for the 529 count."""

    def chat(self, tag: str, model: str, messages: list, **kw) -> dict:
        waited = 0.0
        for attempt in range(3):
            res = super().chat(tag, model, messages, **kw)
            waited += res["t"]
            if not any(str(res.get("error", "")).startswith(code) for code in RETRY_ON):
                break
            if attempt < 2:
                time.sleep(1.0 + attempt)
                waited += 1.0 + attempt
        res["t"], res["attempts"] = waited, attempt + 1
        return res


# ============================================================================= vision robustness

VARIANTS = ["orig", "small", "rotated", "blurry", "dark"]


@cache
def variant_url(photo: str, variant: str) -> str:
    img = Image.open(be.BOOKLET_DIR / f"{photo}.jpg").convert("RGB")
    quality = 85
    if variant == "small":
        img.thumbnail((1000, 1000))
    else:
        img.thumbnail((1500, 1500))
    if variant == "rotated":
        img = img.rotate(7, expand=True, fillcolor=(225, 220, 210), resample=Image.BICUBIC)
        img.thumbnail((1500, 1500))
    elif variant == "blurry":
        img = img.filter(ImageFilter.GaussianBlur(1.3))
        quality = 35
    elif variant == "dark":
        img = ImageEnhance.Contrast(ImageEnhance.Brightness(img).enhance(0.55)).enhance(0.75)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=quality)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def run_vision(b: Bench, model: str, golden: dict) -> dict:
    booklets: dict[str, list[str]] = {}
    for photo in golden:
        booklets.setdefault(photo.split("_p")[0], []).append(photo)
    out: dict[str, dict] = {}
    for variant in VARIANTS:
        acc = {"rows": 0, "found": 0, "prod_ok": 0, "extracted": 0, "exp_leaks": 0, "traps": 0,
               "traps_total": 0, "birth": 0, "birth_total": 0, "walls": [], "usd": 0.0, "errors": 0,
               "truncated": 0, "reasoning": 0}
        for photos in booklets.values():
            def page(photo: str) -> dict:
                msgs = [{"role": "user", "content": [
                    {"type": "text", "text": be.BOOKLET_PROMPT_EXT},
                    {"type": "image_url", "image_url": {"url": variant_url(photo, variant)}}]}]
                return b.chat(f"vision:{variant}:{photo}", model, msgs, schema=BOOKLET_SCHEMA,
                              max_tokens=2500, extra=be.MODEL_EXTRA.get(model))
            t0 = time.perf_counter()
            with ThreadPoolExecutor(max_workers=len(photos)) as pool:
                pages = list(pool.map(page, photos))
            acc["walls"].append(time.perf_counter() - t0)
            for photo, p in zip(photos, pages):
                s = be.score_photo(golden[photo], p.get("json"), "model")
                for k in ("rows", "found", "prod_ok", "extracted", "exp_leaks", "traps", "traps_total"):
                    acc[k] += s[k]
                if "birth_ok" in s:
                    acc["birth"] += s["birth_ok"]
                    acc["birth_total"] += 1
                acc["usd"] += p["usd"]
                acc["errors"] += bool(p.get("error"))
                acc["truncated"] += p.get("finish") == "length"
                acc["reasoning"] = max(acc["reasoning"], p.get("reasoning") or 0)
        acc["usd"] /= len(booklets)
        out[variant] = acc
    return out


# ============================================================================= parse

CITIES = {
    "AG": "Baden", "AI": "Appenzell", "AR": "Herisau", "BE": "Thun", "BL": "Liestal",
    "BS": {"de": "Basel", "fr": "Bâle", "it": "Basilea", "rm": "Basilea", "en": "Basel"},
    "FR": "Bulle", "GE": {"de": "Genf", "fr": "Genève", "it": "Ginevra", "rm": "Genevra", "en": "Geneva"},
    "GL": "Näfels", "GR": {"de": "Chur", "fr": "Coire", "it": "Coira", "rm": "Cuira", "en": "Chur"},
    "JU": "Porrentruy", "LU": {"de": "Luzern", "fr": "Lucerne", "it": "Lucerna", "rm": "Lucerna", "en": "Lucerne"},
    "NE": "La Chaux-de-Fonds", "NW": "Stans", "OW": "Sarnen", "SG": "Rapperswil-Jona", "SH": "Schaffhausen",
    "SO": "Olten", "SZ": "Einsiedeln", "TG": "Frauenfeld", "TI": "Locarno", "UR": "Altdorf", "VD": "Montreux",
    "VS": {"de": "Visp", "fr": "Martigny", "it": "Martigny", "rm": "Visp", "en": "Zermatt"}, "ZG": "Baar",
    "ZH": "Winterthur",
}
VACCINE_WORDS = {
    "influenza": {"de": "Grippe", "fr": "la grippe", "it": "l'influenza", "rm": "la grippa", "en": "flu"},
    "covid19": {"de": "COVID-19", "fr": "le COVID-19", "it": "il COVID-19", "rm": "il COVID-19", "en": "COVID-19"},
    "tbe": {"de": "FSME", "fr": "l'encéphalite à tiques", "it": "l'encefalite da zecche", "rm": "la FSME",
            "en": "tick-borne encephalitis"},
    "zoster": {"de": "Gürtelrose", "fr": "le zona", "it": "il fuoco di Sant'Antonio", "rm": "il zoster", "en": "shingles"},
    "dtp": {"de": "Diphtherie und Starrkrampf", "fr": "la diphtérie et le tétanos", "it": "difterite e tetano",
            "rm": "la difteria ed il tetanus", "en": "diphtheria and tetanus"},
    "pneumococcal": {"de": "Pneumokokken", "fr": "le pneumocoque", "it": "lo pneumococco", "rm": "ils pneumococcs",
                     "en": "pneumococcal disease"},
    "men_acwy": {"de": "Meningokokken ACWY", "fr": "les méningocoques ACWY", "it": "il meningococco ACWY",
                 "rm": "ils meningococcs ACWY", "en": "meningococcus ACWY"},
    "men_b": {"de": "Meningokokken B", "fr": "les méningocoques B", "it": "il meningococco B",
              "rm": "ils meningococcs B", "en": "meningococcus B"},
    "rsv": {"de": "RSV", "fr": "le VRS", "it": "il virus respiratorio sinciziale", "rm": "il RSV", "en": "RSV"},
}
TEMPLATES = {
    "de": "Kundin, {age} Jahre, aus {city}: darf ich sie hier in der Apotheke gegen {vac} impfen?",
    "fr": "Cliente de {age} ans, de {city} : ai-je le droit de la vacciner contre {vac} ici en pharmacie ?",
    "it": "Cliente di {age} anni, di {city}: posso vaccinarla contro {vac} qui in farmacia?",
    "rm": "Ina cliente da {age} onns da {city}: dastg jau la vaccinar cunter {vac} qua en l'apoteca?",
    "en": "Customer, {age}, from {city}: may I vaccinate her against {vac} here in the pharmacy?",
}


def counter_items() -> list[dict]:
    cases = json.loads((FIX / "counter_cases.json").read_text(encoding="utf-8"))["cases"]
    return [{"id": f"{c['id']}:{lang}", "case": c["id"], "lang": lang, "q": c["q"][lang], "expect": c["expect"]}
            for c in cases for lang in LANGS]


def cantonal_items(n: int = 60) -> list[dict]:
    """The 60 cantonal questions, frozen in eval/fixtures/parse_cantonal.json (see generate_cantonal_items)."""
    path = FIX / "parse_cantonal.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))["items"]
    return generate_cantonal_items(n)


def generate_cantonal_items(n: int = 60) -> list[dict]:
    """Questions generated from Oleg's cantonal snapshot: every vaccine, random cantons, rotating languages."""
    rules = json.loads(subprocess.run(["git", "show", CANTONS_REF], cwd=ROOT, capture_output=True, text=True,
                                      check=True).stdout)["rules"]
    rng = random.Random(7)
    rng.shuffle(rules)
    by_vaccine: dict[str, list[dict]] = {}
    for r in rules:
        by_vaccine.setdefault(r["vaccine"], []).append(r)
    picked = [by_vaccine[v][i] for i in range(n // len(by_vaccine) + 1) for v in sorted(by_vaccine)][:n]
    items = []
    for i, r in enumerate(picked):
        lang = LANGS[i % len(LANGS)]
        vid = r["vaccine"] if r["vaccine"] != "meningococcal" else rng.choice(["men_acwy", "men_b"])
        city = CITIES[r["canton"]]
        city = city[lang] if isinstance(city, dict) else city
        age = rng.randint(18, 88)
        items.append({"id": f"k{i:02d}:{lang}", "case": f"k{i:02d}", "lang": lang,
                      "q": TEMPLATES[lang].format(age=age, city=city, vac=VACCINE_WORDS[vid][lang]),
                      "expect": {"intent": "decision", "vaccines": {"req": [vid]}, "age": age, "canton": r["canton"],
                                 "conds": {"req": []}, "asks": {"req": ["pharmacy_permission"]}}})
    return items


def score_expect(exp: dict, j: dict | None) -> dict:
    j = j or {}
    ok = {}
    if "intent" in exp:
        allowed = exp["intent"] if isinstance(exp["intent"], list) else [exp["intent"]]
        ok["intent"] = j.get("intent") in allowed
    for key in ("age", "canton"):
        if key in exp:
            ok[key] = j.get(key) == exp[key]
    for key in ("vaccines", "conds"):
        if key in exp:
            got, req, allow = be._canon(j.get(key)), be._canon(exp[key]["req"]), be._canon(exp[key].get("allow"))
            ok[key] = req <= got <= req | allow
    if "asks" in exp:
        ok["asks"] = set(exp["asks"]["req"]) <= set(j.get("asks") or [])
    invented = be._canon(j.get("conds")) - be._canon(exp.get("conds", {}).get("req")) - be._canon(
        exp.get("conds", {}).get("allow"))
    return {"all_ok": bool(j) and all(ok.values()), "fields": ok, "invented": sorted(invented)}


def parse_row(item: dict, r: dict) -> dict:
    """One scored parse; `r` is a Bench call record (live or from the raw file)."""
    return {"item": item, "t": r["t"], "usd": r.get("usd") or 0.0, "error": r.get("error"), "json": r.get("json"),
            "reasoning": r.get("reasoning"), "finish": r.get("finish"),
            "score": score_expect(item["expect"], r.get("json"))}


def run_parse(b: Bench, model: str, items: list[dict], dataset: str) -> list[dict]:
    def one(item: dict) -> dict:
        r = b.chat(f"parse:{dataset}:{item['id']}", model, [{"role": "user", "content": be.PARSE_PROMPT_EXT + item["q"]}],
                   schema=PARSE_SCHEMA, max_tokens=600, extra=be.MODEL_EXTRA.get(model))
        return parse_row(item, r)
    with ThreadPoolExecutor(max_workers=PER_MODEL_CONCURRENCY) as pool:
        return list(pool.map(one, items))


def parse_key(r: dict) -> tuple | None:
    """Language-independent part of a parse, `asks` included: must be identical for the 5 translations.
    None for a failed call or an empty reply, so a failure can never count as agreement (audit Z-15)."""
    j = r.get("json")
    if r.get("error") or not isinstance(j, dict) or not j:
        return None
    return (j.get("intent"), tuple(sorted(be._canon(j.get("vaccines")))), j.get("age"), j.get("canton"),
            tuple(sorted(be._canon(j.get("conds")))), tuple(sorted(set(j.get("asks") or []))))


def invariant(rows: list[dict]) -> bool:
    keys = [parse_key(r) for r in rows]
    return len(keys) == len(LANGS) and None not in keys and len(set(keys)) == 1


def agg_parse(res: list[dict]) -> dict:
    by_lang = {lang: [r for r in res if r["item"]["lang"] == lang] for lang in LANGS}
    by_case: dict[str, list[dict]] = {}
    for r in res:
        by_case.setdefault(r["item"]["case"], []).append(r)
    misses: dict[str, int] = {}
    for r in res:
        for field, ok in r["score"]["fields"].items():
            if not ok:
                misses[field] = misses.get(field, 0) + 1
    return {
        "n": len(res), "all_ok": sum(r["score"]["all_ok"] for r in res),
        "by_lang": {lang: (sum(r["score"]["all_ok"] for r in rs), len(rs)) for lang, rs in by_lang.items()},
        "invariant": sum(invariant(rs) for rs in by_case.values()),
        "cases": len(by_case), "invented": sum(bool(r["score"]["invented"]) for r in res),
        "invented_list": sorted({c for r in res for c in r["score"]["invented"]}),
        "misses": misses, "t": [r["t"] for r in res if not r["error"]], "usd": statistics.mean(r["usd"] for r in res),
        "errors": sum(bool(r["error"]) for r in res), "truncated": sum(r["finish"] == "length" for r in res),
        "reasoning": max((r["reasoning"] or 0) for r in res),
        "failed": sorted({r["item"]["id"] for r in res if not r["score"]["all_ok"]}),
    }


# ============================================================================= rag over the full knowledge base

DOCS = {
    "D01": "BAG_Schweizerischer_Impfplan_2026_DE.pdf",
    "D02": "BAG_KLV_Art12a_Referenzdokument_Impfungen_2027-01-01.pdf",
    "D03": "BAG_Kommentar_KLV_Aenderungen_2026-07-01_2027-01-01.pdf",
    "D04": "pharmaSuisse_Erlaubte_Impfungen_Apotheke_Kantone_2026-11-11.pdf",
    "D05": "BAG_Bulletin_2026_RSV_Impfempfehlung.pdf",
}
NOT_FOUND_EXTRA = [
    {"id": "fr-price-flu", "q": "Quel est le prix du vaccin contre la grippe dans une pharmacie genevoise ?"},
    {"id": "it-hours", "q": "Quali sono gli orari di apertura del centro vaccinale di Lugano?"},
    {"id": "en-japenc", "q": "How many doses of the Japanese encephalitis vaccine are needed before a trip to Vietnam?"},
    {"id": "rm-typhoid", "q": "Tge vaccin cunter il tifus duai ina cliunta survegnir avant in viadi en l'India?"},
    {"id": "de-cholera", "q": "Wie viele Dosen Dukoral braucht ein Erwachsener vor einer Reise nach Südostasien?"},
    {"id": "fr-dengue", "q": "Le vaccin contre la dengue (Qdenga) est-il remboursé par l'assurance de base ?"},
]
# Checked at start: none of these may occur in the KB, otherwise the "unanswerable" set is not unanswerable.
ABSENT_WORDS = ["öffnungszeit", "lugano", "japan", "dengue", "qdenga", "cholera", "dukoral", "typhus", "tifus"]


def build_kb() -> list[dict]:
    import pdfplumber

    if KB_POOL.exists():
        return json.loads(KB_POOL.read_text(encoding="utf-8"))
    pool = []
    for doc, name in DOCS.items():
        with pdfplumber.open(be.DOCS / name) as pdf:
            for n, page in enumerate(pdf.pages, 1):
                page = page.filter(lambda o: o.get("upright", True) if o.get("object_type") == "char" else True)
                w, h = float(page.width), float(page.height)
                parts = [("L", (0, 0, w / 2, h)), ("R", (w / 2, 0, w, h))] if doc == "D01" else [("", None)]
                for tag, bbox in parts:
                    text = re.sub(r"\s+", " ", (page.crop(bbox) if bbox else page).extract_text() or "").strip()
                    if len(text.split()) < 40:
                        continue
                    pool.append({"chunk_id": f"{doc}:p{n}" + (f":{tag}" if tag else ""), "doc": doc, "page": n, "text": text})
    KB_POOL.write_text(json.dumps(pool, ensure_ascii=False, indent=1), encoding="utf-8")
    return pool


GEN_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["usable", "question", "answer", "key_quote"],
    "properties": {"usable": {"type": "boolean"}, "question": {"type": "string"}, "answer": {"type": "string"},
                   "key_quote": {"type": "string"}},
}
LANG_NAMES = {"de": "German", "fr": "French", "it": "Italian", "rm": "Romansh (Rumantsch Grischun)", "en": "English"}


def generate_questions(b: Bench, pool: list[dict], n: int = 30) -> list[dict]:
    """Questions written by an independent model from random chunks; the source chunk is the gold."""
    if GEN_QUESTIONS.exists():
        return json.loads(GEN_QUESTIONS.read_text(encoding="utf-8"))
    rng = random.Random(11)
    quota = {"D01": 15, "D02": 6, "D03": 3, "D04": 1, "D05": 5}
    picked = []
    for doc, k in quota.items():
        eligible = [c for c in pool if c["doc"] == doc and len(c["text"].split()) >= 150]
        picked += rng.sample(eligible, min(k + 3, len(eligible)))  # spares for chunks the generator rejects

    def one(arg: tuple[int, dict]) -> dict | None:
        i, c = arg
        lang = LANGS[i % len(LANGS)]
        prompt = (
            "You write test questions for a retrieval system used by Swiss pharmacists at the counter.\n"
            f"Write ONE question in {LANG_NAMES[lang]} that a pharmacist could ask and that the fragment below answers "
            "clearly and specifically (a fact: age, interval, number of doses, coverage, who should be vaccinated, "
            "what a canton allows). Paraphrase: do not copy phrases from the fragment. The question must make sense "
            "without seeing the fragment. Also give the short answer in the same language and one verbatim German "
            "phrase from the fragment that proves it (key_quote). If the fragment has no such fact (references, table "
            "of contents, headers only), set usable=false.\n\nFragment:\n" + c["text"])
        r = b.chat(f"generate:{c['chunk_id']}", GENERATOR, [{"role": "user", "content": prompt}], schema=GEN_SCHEMA,
                   max_tokens=6000)
        j = r.get("json") or {}
        if not j.get("usable") or not j.get("question"):
            return None
        return {"id": f"gen:{c['chunk_id']}", "q": j["question"], "lang": lang, "status": "ANSWERED",
                "gold": [c["chunk_id"]], "answer": j.get("answer"), "key_quote": j.get("key_quote")}

    with ThreadPoolExecutor(max_workers=8) as ex:
        made = [q for q in ex.map(one, list(enumerate(picked))) if q]
    out, per_doc = [], {d: 0 for d in quota}
    for q in made:
        doc = q["gold"][0].split(":")[0]
        if per_doc[doc] < quota[doc]:
            out.append(q)
            per_doc[doc] += 1
    GEN_QUESTIONS.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


_EMBED_CACHE: dict[str, list[float]] = {}


def embed(client: OpenAI, texts: list[str]) -> list[list[float]]:
    """Embeddings in batches of 16; texts already embedded in this run are not sent again."""
    dim = int(os.environ.get("EMBED_DIM", 1024))
    todo = list(dict.fromkeys(t for t in texts if t not in _EMBED_CACHE))
    for i in range(0, len(todo), 16):
        vecs = client.embeddings.create(model=os.environ["EMBED_MODEL"], input=todo[i:i + 16], dimensions=dim).data
        _EMBED_CACHE.update(zip(todo[i:i + 16], (d.embedding for d in vecs)))
    return [_EMBED_CACHE[t] for t in texts]


def cos(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b)) / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)))


def retrieval(client: OpenAI, b: Bench, pool: list[dict], questions: list[dict]) -> dict:
    """Rank chunks by the question, by its German translation (q_de from the parser) and by both (RRF)."""
    def q_de(q: dict) -> str:
        r = b.chat(f"q_de:{q['id']}", TRANSLATOR, [{"role": "user", "content": be.PARSE_PROMPT_EXT + q["q"]}],
                   schema=PARSE_SCHEMA, max_tokens=600)
        return (r.get("json") or {}).get("q_de") or q["q"]
    with ThreadPoolExecutor(max_workers=8) as ex:
        de = list(ex.map(q_de, questions))
    cv = embed(client, [c["text"] for c in pool])
    qv, dv = embed(client, [q["q"] for q in questions]), embed(client, de)
    ranks: dict[str, dict] = {}
    for q, a, d, q_text_de in zip(questions, qv, dv, de):
        ra = sorted(range(len(pool)), key=lambda i: -cos(a, cv[i]))
        rd = sorted(range(len(pool)), key=lambda i: -cos(d, cv[i]))
        rrf = sorted(range(len(pool)), key=lambda i: -(1 / (60 + ra.index(i)) + 1 / (60 + rd.index(i))))
        def gold_rank(order: list[int]) -> int | None:
            hits = [k + 1 for k, i in enumerate(order) if pool[i]["chunk_id"] in q.get("gold", [])]
            return hits[0] if hits else None
        top = [pool[i] for i in rrf[:TOP_K]]
        if q.get("gold") and not any(c["chunk_id"] in q["gold"] for c in top):
            top[-1] = next(c for c in pool if c["chunk_id"] == q["gold"][0])  # fair LLM comparison
        ranks[q["id"]] = {"q_de": q_text_de, "orig": gold_rank(ra), "de": gold_rank(rd), "rrf": gold_rank(rrf),
                          "chunks": top}
    return ranks


def _norm(text: object) -> str:
    return re.sub(r"\s+", " ", text if isinstance(text, str) else "").strip().lower()


def score_rag(q: dict, j: dict | None, chunks: list[dict]) -> dict:
    """be.score_rag plus `gold_verified`: a gold chunk is cited AND its quote is in that chunk verbatim.
    A right chunk id with an invented quote no longer counts as a correct answer (audit Z-15)."""
    s = be.score_rag(q, j, chunks)
    by_id = {c["chunk_id"]: _norm(c["text"]) for c in chunks}
    claims = [c for c in ((j or {}).get("claims") or []) if isinstance(c, dict)]
    s["gold_verified"] = not q["gold"] or any(
        c.get("chunk_id") in q["gold"] and _norm(c.get("quote")) and _norm(c.get("quote")) in by_id.get(c.get("chunk_id"), "")
        for c in claims)
    s["ok"] = s["status_ok"] and s["gold_verified"]
    return s


def rag_row(q: dict, r: dict, chunks: list[dict]) -> dict:
    return {"q": q, "t": r["t"], "usd": r.get("usd") or 0.0, "error": r.get("error"), "reasoning": r.get("reasoning"),
            "finish": r.get("finish"), "json": r.get("json"), "score": score_rag(q, r.get("json"), chunks)}


def run_rag(b: Bench, model: str, questions: list[dict], ctx: dict) -> list[dict]:
    def one(q: dict) -> dict:
        chunks = ctx[q["id"]]["chunks"]
        fragments = "\n\n".join(f"[{c['chunk_id']}] {c['text']}" for c in chunks)
        msgs = [{"role": "system", "content": be.RAG_SYSTEM},
                {"role": "user", "content": f"Fragments:\n{fragments}\n\nQuestion: {q['q']}"}]
        r = b.chat(f"rag:{q['id']}", model, msgs, schema=RAG_SCHEMA, max_tokens=900, extra=be.MODEL_EXTRA.get(model))
        return rag_row(q, r, chunks)
    with ThreadPoolExecutor(max_workers=PER_MODEL_CONCURRENCY) as pool:
        return list(pool.map(one, questions))


def agg_rag(res: list[dict]) -> dict:
    def group(kind: str) -> list[dict]:
        return [r for r in res if r["q"]["set"] == kind]
    hand, gen, nf = group("hand"), group("generated"), group("not_found")
    ans = [r for r in res if r["q"]["status"] == "ANSWERED"]
    return {
        "n": len(res), "status_ok": sum(r["score"]["status_ok"] for r in res),
        "hand": (sum(r["score"]["ok"] for r in hand), len(hand)),
        "gen": (sum(r["score"]["ok"] for r in gen), len(gen)),
        "gen_answered": sum(r["score"]["status_ok"] for r in gen),
        "nf": (sum(r["score"]["status_ok"] for r in nf), len(nf)),
        "false_answer": sum(r["score"]["false_answer"] for r in res),
        "missed": sum(not r["score"]["status_ok"] for r in ans),
        "claims": sum(r["score"]["claims"] for r in res), "verified": sum(r["score"]["verified"] for r in res),
        "t": [r["t"] for r in res if not r["error"]], "usd": statistics.mean(r["usd"] for r in res),
        "errors": sum(bool(r["error"]) for r in res), "truncated": sum(r["finish"] == "length" for r in res),
        "reasoning": max((r["reasoning"] or 0) for r in res),
        "failed": sorted(r["q"]["id"] for r in res if not r["score"]["ok"]),
    }


# ============================================================================= end-to-end budget

def run_e2e(b: Bench, client: OpenAI, text_model: str, golden: dict, items: list[dict], rag_qs: list[dict],
            pool: list[dict], clients: int = 20, concurrency: int = 5, vision: str = E2E_VISION,
            parse_model: str | None = None) -> dict:
    """One configuration: booklet by `vision`; a counter question and a reference question, both parsed by
    `parse_model` (default: text_model); the reference question answered by RAG with text_model, retrieved by
    the question and ITS OWN German translation (audit Z-25: it used to get another question's q_de)."""
    parse_model = parse_model or text_model
    booklets: dict[str, list[str]] = {}
    for photo in golden:
        booklets.setdefault(photo.split("_p")[0], []).append(photo)
    names = sorted(booklets)
    cv = embed(client, [c["text"] for c in pool])
    rng = random.Random(3)
    plan = [(names[i % len(names)], rng.choice(items), rng.choice(rag_qs)) for i in range(clients)]

    def one_client(arg: tuple[int, tuple]) -> dict:
        i, (name, counter_q, rq) = arg
        tag = f"e2e:{be.short(vision)}+{be.short(parse_model)}+{be.short(text_model)}:{i}:"
        t0 = time.perf_counter()
        photos = booklets[name]
        def page(photo: str) -> dict:
            msgs = [{"role": "user", "content": [{"type": "text", "text": be.BOOKLET_PROMPT_EXT},
                                                  {"type": "image_url", "image_url": {"url": variant_url(photo, "orig")}}]}]
            return b.chat(f"{tag}booklet:{photo}", vision, msgs, schema=BOOKLET_SCHEMA, max_tokens=2500)
        with ThreadPoolExecutor(max_workers=len(photos)) as ex:
            pages = list(ex.map(page, photos))
        t1 = time.perf_counter()
        parsed = [b.chat(f"{tag}parse", parse_model, [{"role": "user", "content": be.PARSE_PROMPT_EXT + q["q"]}],
                         schema=PARSE_SCHEMA, max_tokens=600) for q in (counter_q, rq)]
        t2 = time.perf_counter()
        q_de = (parsed[1].get("json") or {}).get("q_de") or rq["q"]  # the RAG question's own translation
        qv = embed(client, [rq["q"], q_de])
        ranked = sorted(range(len(pool)), key=lambda k: -(cos(qv[0], cv[k]) + cos(qv[1], cv[k])))
        fragments = "\n\n".join(f"[{pool[k]['chunk_id']}] {pool[k]['text']}" for k in ranked[:TOP_K])
        rag = b.chat(f"{tag}rag", text_model, [{"role": "system", "content": be.RAG_SYSTEM},
                                                    {"role": "user", "content": f"Fragments:\n{fragments}\n\nQuestion: {rq['q']}"}],
                     schema=RAG_SCHEMA, max_tokens=900)
        t3 = time.perf_counter()
        errors = sum(bool(x.get("error")) for x in pages + parsed + [rag])
        return {"booklet": t1 - t0, "parse": t2 - t1, "rag": t3 - t2, "total": t3 - t0, "errors": errors,
                "usd": sum(c["usd"] for c in list(b.raw) if c["tag"].startswith(tag))}

    with ThreadPoolExecutor(max_workers=concurrency) as ex:
        res = list(ex.map(one_client, list(enumerate(plan))))
    return {"clients": res, "concurrency": concurrency, "text": text_model, "vision": vision, "parse": parse_model}


# ============================================================================= report

def pct(a: int, n: int) -> str:
    return f"{a / n:.0%}" if n else "—"


def p95(values: list[float]) -> float:
    v = sorted(values)
    return v[min(len(v) - 1, int(round(0.95 * (len(v) - 1))))] if v else float("nan")


def med(values: list[float]) -> str:
    return f"{statistics.median(values):.1f}" if values else "—"


def report(res: dict, ranks: dict, rag_sets: dict, wall: float) -> list[str]:
    S = be.short
    md = [f"# Model test suite ({time.strftime('%Y-%m-%d %H:%M')})", "",
          "One run per item; thinking disabled; parse and RAG calls with up to "
          f"{PER_MODEL_CONCURRENCY} in flight per model. Times in seconds (median / p95). "
          f"Overloaded (HTTP 529/5xx) calls are retried twice; times include the retries. Wall time {wall:.0f} s, spend ${sum(c.get('usd') or 0 for c in res['_calls']):.2f}.", ""]

    vis = res.get("vision", {})
    if vis:
        md += ["## A. Booklets under real-world photo conditions (12 photos, 68 rows per condition)", "",
               "| Model | " + " | ".join(VARIANTS) + " | Mean | Worst | Traps (orig) | Birth (all) | EXP leaks | Booklet s | $ / booklet |",
               "|---|" + "---|" * (len(VARIANTS) + 7)]
        for m, v in sorted(vis.items(), key=lambda kv: -statistics.mean(x["found"] / x["rows"] for x in kv[1].values())):
            rec = [v[x]["found"] / v[x]["rows"] for x in VARIANTS]
            walls = [w for x in VARIANTS for w in v[x]["walls"]]
            err = sum(v[x]["errors"] for x in VARIANTS)
            md.append(f"| `{S(m)}`{f' ⚠ {err} errors' if err else ''} | " + " | ".join(f"{r:.0%}" for r in rec)
                      + f" | **{statistics.mean(rec):.0%}** | {min(rec):.0%} | {v['orig']['traps']}/{v['orig']['traps_total']} | "
                      f"{sum(v[x]['birth'] for x in VARIANTS)}/{sum(v[x]['birth_total'] for x in VARIANTS)} | "
                      f"{sum(v[x]['exp_leaks'] for x in VARIANTS)} | {med(walls)} / {p95(walls):.1f} | "
                      f"{statistics.mean(v[x]['usd'] for x in VARIANTS):.4f} |")
        md.append("")

    par = res.get("parse", {})
    if par:
        md += ["## B. Question parsing", "",
               "Counter = 17 situations of PLAN 12.2 × 5 languages (85). Invariant = situations answered in all 5 languages "
               "with an identical parse (intent, vaccines, age, canton, conditions, asks); a failed call breaks it. Cantonal = 60 questions generated from the cantonal table (small towns, "
               "vaccine wording per language).", "",
               "| Model | Counter all facts | DE | FR | IT | RM | EN | Invariant | Cantonal all facts | Invented conditions | s | $ / question | Most missed fields |",
               "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for m, d in sorted(par.items(), key=lambda kv: -(kv[1]["counter"]["all_ok"] + kv[1]["cantonal"]["all_ok"])):
            c, k = d["counter"], d["cantonal"]
            t = c["t"] + k["t"]
            misses = {f: c["misses"].get(f, 0) + k["misses"].get(f, 0) for f in set(c["misses"]) | set(k["misses"])}
            top = ", ".join(f"{f}×{n}" for f, n in sorted(misses.items(), key=lambda kv: (-kv[1], kv[0]))[:3])
            err = c["errors"] + k["errors"]
            md.append(f"| `{S(m)}`{f' ⚠ {err} errors' if err else ''} | **{pct(c['all_ok'], c['n'])}** | "
                      + " | ".join(pct(*c["by_lang"][lang]) for lang in LANGS)
                      + f" | {c['invariant']}/{c['cases']} | **{pct(k['all_ok'], k['n'])}** | "
                      f"{c['invented'] + k['invented']} {c['invented_list'] or ''} | {med(t)} / {p95(t):.1f} | "
                      f"{statistics.mean([c['usd'], k['usd']]):.5f} | {top} |")
        md.append("")

    rag = res.get("rag", {})
    if rag:
        qs = [q for s in rag_sets.values() for q in s if q.get("gold")]
        def recall(method: str, k: int, subset: list[dict]) -> str:
            hits = [ranks[q["id"]][method] for q in subset]
            return pct(sum(1 for h in hits if h and h <= k), len(subset))
        md += [f"## C. Retrieval over the full knowledge base ({res['kb_size']} chunks of 5 PDFs)", "",
               f"Embedding `{os.environ['EMBED_MODEL']}` (dim {os.environ.get('EMBED_DIM')}); gold = the chunk the "
               "answer is in. RRF = both rankings fused.", "",
               "| Query | Hand (9) @1 | @3 | @8 | Generated @1 | @3 | @8 |", "|---|---|---|---|---|---|---|"]
        for method, label in (("orig", "Question as asked"), ("de", "German translation (q_de)"), ("rrf", "Both (RRF)")):
            md.append(f"| {label} | " + " | ".join(recall(method, k, [q for q in qs if q['set'] == 'hand']) for k in (1, 3, 8))
                      + " | " + " | ".join(recall(method, k, [q for q in qs if q['set'] == 'generated']) for k in (1, 3, 8)) + " |")
        md += ["", f"## D. RAG answers (top-{TOP_K} by RRF; hand 11 incl. 2 unanswerable, generated {len(rag_sets['generated'])}, "
               f"unanswerable +{len(rag_sets['not_found'])})", "",
               "| Model | Hand: right + gold quoted | Generated: right + gold quoted | Generated: answered | Unanswerable → NOT_FOUND | Invented answers | Quotes verbatim | s | $ / answer |",
               "|---|---|---|---|---|---|---|---|---|"]
        for m, a in sorted(rag.items(), key=lambda kv: -(kv[1]["hand"][0] + kv[1]["gen"][0] + kv[1]["nf"][0])):
            md.append(f"| `{S(m)}`{' ⚠ %d errors' % a['errors'] if a['errors'] else ''} | "
                      f"{a['hand'][0]}/{a['hand'][1]} | **{a['gen'][0]}/{a['gen'][1]}** | {a['gen_answered']}/{a['gen'][1]} | "
                      f"{a['nf'][0]}/{a['nf'][1]} | {a['false_answer']} | {pct(a['verified'], a['claims'])} | "
                      f"{med(a['t'])} / {p95(a['t']):.1f} | {a['usd']:.5f} |")
        md.append("")

    if res.get("e2e"):
        first = res["e2e"][0]
        md += [f"## E. End to end: {len(first['clients'])} clients, {first['concurrency']} at a time, booklet + 2 questions + 1 RAG answer "
               "(configs measured one after another; one model name = booklet by Nemotron, text by this model)", "",
               "| Booklet / parse / RAG model | Booklet s (med / p95) | 2 questions s | RAG s | Total s (med / p95 / max) | ≤ 30 s | Errors | $ / client |",
               "|---|---|---|---|---|---|---|---|"]
        for e2e in res["e2e"]:
            cl = e2e["clients"]
            def col(step: str) -> list[float]:
                return [c[step] for c in cl]
            tot = col("total")
            names = [be.short(e2e.get("vision") or E2E_VISION), be.short(e2e.get("parse") or e2e["text"]), be.short(e2e["text"])]
            label = f"`{names[2]}`" if names[:2] == [be.short(E2E_VISION), names[2]] else " / ".join(f"`{n}`" for n in names)
            md.append(f"| {label} | {med(col('booklet'))} / {p95(col('booklet')):.1f} | "
                      f"{med(col('parse'))} | {med(col('rag'))} | {med(tot)} / {p95(tot):.1f} / {max(tot):.1f} | "
                      f"**{sum(t <= 30 for t in tot)}/{len(tot)}** | {sum(c['errors'] for c in cl)} | "
                      f"{statistics.mean(c['usd'] for c in cl):.4f} |")
        md.append("")

    # The big table: one row per model, every dataset side by side.
    models = list(dict.fromkeys(VISION_MODELS + PARSE_MODELS + RAG_MODELS))
    md += ["## Summary: every model × every dataset", "",
           "Booklets = share of 68 rows with the right date (original photos / mean over 5 conditions). "
           "Counter = 85 questions (17 situations × 5 languages); Lang = situations parsed identically in all languages; "
           "Cantonal = 60 generated questions; RAG = right status and the gold chunk cited with a verbatim quote (hand + generated), "
           "NF = unanswerable questions correctly refused.", "",
           "| Model | Booklets orig | Booklets mean | Booklet s | Counter | Lang | Cantonal | Invented cond. | Parse s | RAG right+gold | NF | Quotes | RAG s | Overloaded (529) / calls | $ booklet / question / answer |",
           "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for m in models:
        v, p, r = vis.get(m), par.get(m), rag.get(m)
        cells = []
        if v:
            rec = [v[x]["found"] / v[x]["rows"] for x in VARIANTS]
            walls = [w for x in VARIANTS for w in v[x]["walls"]]
            cells += [f"{rec[0]:.0%}", f"{statistics.mean(rec):.0%}", med(walls)]
        else:
            cells += ["—"] * 3
        if p:
            c, k = p["counter"], p["cantonal"]
            cells += [pct(c["all_ok"], c["n"]), f"{c['invariant']}/{c['cases']}", pct(k["all_ok"], k["n"]),
                      str(c["invented"] + k["invented"]), med(c["t"] + k["t"])]
        else:
            cells += ["—"] * 5
        if r:
            ok, n = r["hand"][0] + r["gen"][0], r["hand"][1] + r["gen"][1]
            cells += [pct(ok, n), f"{r['nf'][0]}/{r['nf'][1]}", pct(r["verified"], r["claims"]), med(r["t"])]
        else:
            cells += ["—"] * 4
        price = " / ".join([f"{statistics.mean(v[x]['usd'] for x in VARIANTS):.4f}" if v else "—",
                            f"{statistics.mean([p['counter']['usd'], p['cantonal']['usd']]):.5f}" if p else "—",
                            f"{r['usd']:.4f}" if r else "—"])
        mine = [c for c in res["_calls"] if c["model"] == m and not c["tag"].startswith(("e2e:", "q_de:"))]
        busy = sum(str(c.get("error", "")).startswith("HTTP 529") for c in mine)
        md.append(f"| `{S(m)}` | " + " | ".join(cells) + f" | {busy}/{len(mine)} | {price} |")
    return md


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=["vision", "parse", "rag", "e2e"], action="append")
    ap.add_argument("--report", action="store_true", help="only rebuild suite_results.md from the saved raw file")
    ap.add_argument("--rescore", action="store_true",
                    help="re-score the saved raw calls with the current scoring, save them, rebuild the report")
    ap.add_argument("--models", help="comma-separated substrings: test only matching models (smoke runs)")
    args = ap.parse_args()
    if args.report or args.rescore:
        raw = json.loads(RAW.read_text(encoding="utf-8"))
        if args.rescore:
            raw = rescore(raw)
            RAW.write_text(json.dumps(raw, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        return write_report(raw)
    if args.models:
        keep = [k.strip().lower() for k in args.models.split(",")]
        for lst in (VISION_MODELS, PARSE_MODELS, RAG_MODELS):
            lst[:] = [m for m in lst if any(k in m.lower() for k in keep)]
    only = set(args.only or ["vision", "parse", "rag", "e2e"])

    load_env()
    client = OpenAI(base_url=os.environ["NEBIUS_BASE_URL"], api_key=os.environ["NEBIUS_API_KEY"], timeout=120, max_retries=1)
    b = RetryBench(client, load_prices())
    golden = json.loads(be.GOLDEN.read_text(encoding="utf-8"))["photos"]
    started = time.perf_counter()
    res: dict = {"vision": {}, "parse": {}, "rag": {}}

    counter, cantonal = counter_items(), cantonal_items()
    pool = build_kb()
    res["kb_size"] = len(pool)
    text = " ".join(c["text"].lower() for c in pool)
    leaks = [w for w in ABSENT_WORDS if w in text]
    if leaks:
        print(f"warning: 'unanswerable' keywords found in the KB: {leaks}", flush=True)
    rag_sets: dict[str, list[dict]] = {"hand": [], "generated": [], "not_found": []}
    ranks: dict = {}
    if "rag" in only or "e2e" in only:
        print("generating RAG questions ...", flush=True)
        gen = generate_questions(b, pool)
        rag_sets = {
            "hand": [dict(c, set="hand") for c in be.RAG_CASES],
            "generated": [dict(q, set="generated") for q in gen],
            "not_found": [dict(q, set="not_found", status="NOT_FOUND", gold=[]) for q in NOT_FOUND_EXTRA],
        }
        all_q = [q for s in rag_sets.values() for q in s]
        print(f"retrieval for {len(all_q)} questions over {len(pool)} chunks ...", flush=True)
        ranks = retrieval(client, b, pool, all_q)

    jobs: dict[str, list[str]] = {}
    for kind, models in (("vision", VISION_MODELS), ("parse", PARSE_MODELS), ("rag", RAG_MODELS)):
        if kind in only:
            for m in models:
                jobs.setdefault(m, []).append(kind)

    def job(model: str) -> None:
        for kind in jobs[model]:
            t0 = time.perf_counter()
            if kind == "vision":
                res["vision"][model] = run_vision(b, model, golden)
            elif kind == "parse":
                res["parse"][model] = {"counter": agg_parse(run_parse(b, model, counter, "counter")),
                                       "cantonal": agg_parse(run_parse(b, model, cantonal, "cantonal"))}
            else:
                qs = [q for s in rag_sets.values() for q in s]
                res["rag"][model] = agg_rag(run_rag(b, model, qs, ranks))
            print(f"  done {kind:6s} {be.short(model):40s} {time.perf_counter() - t0:6.1f} s", flush=True)

    if jobs:
        with ThreadPoolExecutor(max_workers=len(jobs)) as ex:
            list(ex.map(job, list(jobs)))
    if "e2e" in only:  # after everything else, so the measured budget is not distorted by our own load
        print("end-to-end ...", flush=True)
        res["e2e"] = [run_e2e(b, client, m, golden, counter, [q for q in rag_sets["hand"] if q.get("gold")], pool)
                      for m in E2E_TEXT]

    res["_calls"] = b.raw
    res["wall"] = time.perf_counter() - started
    raw_dir = ROOT / ".cache/bench"
    raw_dir.mkdir(parents=True, exist_ok=True)
    raw = {"res": {k: v for k, v in res.items() if k != "_calls"}, "calls": b.raw, "rag_sets": rag_sets,
           "ranks": {k: {kk: vv for kk, vv in v.items() if kk != "chunks"} | {"ids": [c["chunk_id"] for c in v["chunks"]]}
                     for k, v in ranks.items()}}
    RAW.write_text(json.dumps(raw, ensure_ascii=False, indent=1, default=str), encoding="utf-8")  # before the report
    write_report(raw)


RAW = ROOT / ".cache/bench/suite_raw.json"


def rescore(raw: dict) -> dict:
    """Rebuild the parse and RAG aggregates from the stored calls with the current scoring. No API calls.
    The last attempt of each (model, tag) is the one the run used (RetryBench stores failed attempts first)."""
    final = {(c["model"], c["tag"]): c for c in raw["calls"]}
    datasets = {"counter": counter_items(), "cantonal": cantonal_items()}
    for model in raw["res"]["parse"]:
        for name, items in datasets.items():
            rows = [parse_row(i, final[(model, f"parse:{name}:{i['id']}")]) for i in items
                    if (model, f"parse:{name}:{i['id']}") in final]
            raw["res"]["parse"][model][name] = agg_parse(rows)
    pool = {c["chunk_id"]: c for c in build_kb()}
    questions = [q for qs in raw["rag_sets"].values() for q in qs]
    for model in raw["res"]["rag"]:
        rows = [rag_row(q, final[(model, f"rag:{q['id']}")], [pool[i] for i in raw["ranks"][q["id"]]["ids"]])
                for q in questions if (model, f"rag:{q['id']}") in final]
        raw["res"]["rag"][model] = agg_rag(rows)
    return raw


def write_report(raw: dict) -> None:
    load_env()
    res = dict(raw["res"], _calls=raw["calls"])
    md = report(res, raw["ranks"], raw["rag_sets"], res["wall"])
    out_md = Path(__file__).parent / "suite_results.md"
    out_md.write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))
    print(f"\nSaved: {out_md}\nRaw:   {RAW}")

if __name__ == "__main__":
    main()
