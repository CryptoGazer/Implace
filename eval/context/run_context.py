"""Context across 'Weitere Frage': the counter screen's own request sequence, replayed in process.

Mirrors apps/web/src/components/counter/counter.tsx and carry.ts on main:
- /api/parse gets the new question alone (question0: no records, no facts);
- the age (knownAge), sex and canton of residence (carry.ts) of earlier questions fill the gaps;
- plan "unknown" ends the turn (no merge of facts), plan "rag" gives the documents only;
- facts = earlier answers + the parse's fact_updates; /api/decide, then one follow-up at a time
  (onAnswer: yes / no / null for "Weiss nicht"); doses a question named (AskResult.told) are kept.
The expected answer is the engine's on the scenario's true final state (gold), without a model.

    services/api/.venv/bin/python eval/context/run_context.py [--runs 2] [--only T01,T03] [--lang de]
Data: eval/fixtures/context_cases.json. Report: .cache/bench/context_eval.md (gitignored).
"""

from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "services/api"))

from app.routes.ask import decide, parse  # noqa: E402
from app.settings import as_of  # noqa: E402
from contracts import AskRequest, ParsedQuestion, VaccinationRecord  # noqa: E402
from llm.client import LLMUnavailable  # noqa: E402

TODAY = as_of()
LANGS = ("de", "fr", "it", "en")
CANTON = "ZH"  # the pharmacy's canton (the screen's default)
ANSWER = {"ja": True, "nein": False, "weiss": None}


RETRIES = {"n": 0}


def again(fn, *args):
    """The screen's "Erneut versuchen": a model outage (Nebius queue) is retried, not scored."""
    for attempt in range(3):
        try:
            return fn(*args)
        except LLMUnavailable:
            if attempt == 2:
                raise
            RETRIES["n"] += 1


def record(i: int, r: dict, evidence: str) -> VaccinationRecord:
    return VaccinationRecord(id=f"g{i}", antigens=r["antigens"], date=date.fromisoformat(r["date"]),
                             evidence=evidence, source="manual")


class Screen:
    """One person at the counter until 'Neue Person' (counter.tsx state)."""

    def __init__(self, lang: str, gold: dict):
        self.lang = lang
        self.known_age: int | None = None
        self.sex: str | None = None
        self.canton: str | None = None
        self.facts: dict[str, bool | None] = {}
        self.skipped: list[str] = []
        self.told: list[VaccinationRecord] = []
        self.doses_read: set[str] = set()
        self.born = gold.get("born")
        self.booklet = [record(i, r, "documented") for i, r in enumerate(gold.get("booklet", []), 1)]

    def request(self, p: ParsedQuestion, q: str, facts: dict) -> AskRequest:
        # carry.ts: the question's own words first, earlier questions for the gaps
        about_rule = p.asks == ["pharmacy_permission"]
        carried = p.model_copy(update={
            "age": p.age if p.age is not None else self.known_age,
            "sex": p.sex or self.sex,
            "canton": p.canton or (None if about_rule else self.canton),
        })
        profile = {"birth_date": self.born, "conditions": [], "sex": carried.sex} if self.born else None
        return AskRequest(question=q, lang=self.lang, parsed=carried, profile=profile,
                          records=[*self.booklet, *self.told], pharmacy_canton=CANTON, as_of=TODAY,
                          facts=facts, question_doses_given=q in self.doses_read)

    def ask(self, turn: dict, answers: dict) -> dict:
        q = turn["q"]
        pr = again(parse, AskRequest(question=q, lang=self.lang, records=[], facts={}))
        p = pr.parsed
        out = {"q": q, "plan": pr.plan, "intent": p.intent.value, "vaccines": [v.value for v in p.vaccines],
               "updates": dict(p.fact_updates), "sex": p.sex, "age": p.age, "asked": []}
        if p.age is not None:
            self.known_age = p.age
        about_rule = p.asks == ["pharmacy_permission"]
        self.sex = p.sex or self.sex
        self.canton = self.canton if about_rule else (p.canton or self.canton)
        if pr.plan == "unknown":
            out["end"] = "unknown"
            return out
        self.facts = {**self.facts, **p.fact_updates}
        if pr.plan == "rag":
            out["end"] = "rag"
            return out
        res = again(decide, self.request(p, q, self.facts))
        self.told = [*self.told, *[r.model_copy(update={"id": f"told-{len(self.told) + i + 1}"})
                                   for i, r in enumerate(res.told)]]
        self.doses_read.add(q)
        for _ in range(15):
            a = res.assessment
            if a is None:
                out["end"] = f"no assessment ({res.missing or res.answer[:40]})"
                return out
            open_q = [x.fact for x in a.questions if x.fact not in self.skipped]
            if not open_q:
                break
            fact = open_q[0]
            value = ANSWER[answers.get(fact, "nein")]
            out["asked"].append(f"{fact}={answers.get(fact, 'nein')}")
            self.facts = {**self.facts, fact: value}
            if value is None:
                self.skipped.append(fact)
            res = again(decide, self.request(p, q, self.facts))
        out["end"] = "decision"
        out["cards"] = {v.vaccine.value: card(v) for v in res.assessment.vaccines}
        return out


def card(v) -> tuple:
    return (v.status.value, v.due_date.isoformat() if v.due_date else None,
            tuple(sorted(d.value for d in v.doctor_reasons)))


def expected(sc: dict, lang: str) -> dict:
    """The engine on the true final state, follow-ups answered as in the turns (others 'nein')."""
    g = sc["gold"]
    answers = {k: v for t in sc["turns"][lang] for k, v in t["answers"].items()}
    p = ParsedQuestion(intent="decision", vaccines=g["focus"], age=g["age"], canton=g.get("canton"),
                       q_de="gold", sex=g.get("sex"))
    profile = {"birth_date": g["born"], "conditions": [], "sex": g.get("sex")} if g.get("born") else None
    records = [record(i, r, "documented") for i, r in enumerate(g.get("booklet", []), 1)]
    records += [record(100 + i, r, "self_reported") for i, r in enumerate(g.get("records", []), 1)]
    facts: dict = dict(g["facts"])
    skipped: list[str] = []
    for _ in range(15):
        res = decide(AskRequest(question="gold", lang=lang, parsed=p, profile=profile, records=records,
                                pharmacy_canton=CANTON, as_of=TODAY, facts=facts, question_doses_given=True))
        open_q = [x.fact for x in res.assessment.questions if x.fact not in skipped and x.fact not in facts]
        if not open_q:
            break
        value = ANSWER[answers.get(open_q[0], "nein")]
        facts[open_q[0]] = value
        if value is None:
            skipped.append(open_q[0])
    return {v.vaccine.value: card(v) for v in res.assessment.vaccines}


def run_one(sc: dict, lang: str) -> dict:
    screen = Screen(lang, sc["gold"])
    answers = {k: v for t in sc["turns"][lang] for k, v in t["answers"].items()}
    turns, problems = [], []
    for i, t in enumerate(sc["turns"][lang], 1):
        r = screen.ask(t, answers)
        turns.append(r)
        for fact, value in t.get("expect_updates", {}).items():
            if r["updates"].get(fact) is not value:
                problems.append(f"turn {i}: {fact} should become {value}, parse gave {r['updates'].get(fact)!r}")
        forbid = t.get("forbid_updates", [])
        touched = list(r["updates"]) if forbid == ["*"] else [f for f in forbid if f in r["updates"]]
        if touched:
            problems.append(f"turn {i}: must not touch {touched}, parse set {r['updates']}")
    last = turns[-1]
    end_ok = True
    if not sc["gold"].get("updates_only"):
        if last["end"] != "decision":
            problems.append(f"last turn ended as '{last['end']}' (plan {last['plan']}, intent {last['intent']})")
            end_ok = False
        else:
            want = expected(sc, lang)
            for vac in sc["gold"]["focus"]:
                got = last["cards"].get(vac)
                if got != want.get(vac):
                    problems.append(f"{vac}: screen {got} vs engine on the true state {want.get(vac)}")
                    end_ok = False
    transitions_ok = not any(p.startswith("turn") for p in problems)
    return {"id": sc["id"], "lang": lang, "title": sc["title"], "kind": sc["kind"], "turns": turns,
            "problems": problems, "ok": not problems, "transitions_ok": transitions_ok, "end_ok": end_ok}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=2)
    ap.add_argument("--only", default="")
    ap.add_argument("--lang", default="de,fr,it,en")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--report", default=str(ROOT / ".cache/bench/context_eval.md"))
    args = ap.parse_args()
    cases = json.loads((ROOT / "eval/fixtures/context_cases.json").read_text("utf-8"))["scenarios"]
    if args.only:
        cases = [c for c in cases if c["id"] in args.only.split(",")]
    jobs = [(c, lang) for c in cases for lang in args.lang.split(",") if lang in c["turns"]
            for _ in range(args.runs)]
    with ThreadPoolExecutor(args.workers) as ex:
        results = list(ex.map(lambda j: run_one(*j), jobs))

    def rate(rs, key):
        return f"{sum(r[key] for r in rs)}/{len(rs)}"

    lines = [f"# Context eval ({TODAY}, {args.runs} runs, {len(jobs)} sessions)\n",
             "| ID | Szenario | " + " | ".join(lang.upper() for lang in LANGS) + " | Übergänge | Ende |",
             "|" + "---|" * (len(LANGS) + 4)]
    for c in cases:
        rs = [r for r in results if r["id"] == c["id"]]
        by = {lang: rate([r for r in rs if r["lang"] == lang], "ok") if any(r["lang"] == lang for r in rs) else "—"
              for lang in LANGS}
        lines.append(f"| {c['id']} | {c['title']} | " + " | ".join(by[lang] for lang in LANGS)
                     + f" | {rate(rs, 'transitions_ok')} | {rate(rs, 'end_ok')} |")
    tr = [r for r in results if r["kind"] == "transition"]
    ct = [r for r in results if r["kind"] == "control"]
    lines += ["", f"**All sessions OK: {rate(results, 'ok')}** · transitions {rate(tr, 'ok')} · controls {rate(ct, 'ok')} · "
              + " · ".join(f"{lang.upper()} {rate([r for r in results if r['lang'] == lang], 'ok')}" for lang in LANGS
                           if any(r["lang"] == lang for r in results))
              + f" · model outages retried: {RETRIES['n']}",
              "", "## Problems"]
    for r in results:
        if r["problems"]:
            lines.append(f"- **{r['id']} {r['lang']}**: " + " · ".join(r["problems"]))
            for i, t in enumerate(r["turns"], 1):
                lines.append(f"  - {i}. «{t['q']}» → plan {t['plan']}, intent {t['intent']}, vaccines {t['vaccines']}, "
                             f"updates {t['updates']}, sex {t['sex']}, asked {t['asked']}, end {t.get('end')}")
    report = "\n".join(lines) + "\n"
    Path(args.report).parent.mkdir(parents=True, exist_ok=True)
    Path(args.report).write_text(report, "utf-8")
    print(report)


if __name__ == "__main__":
    main()
