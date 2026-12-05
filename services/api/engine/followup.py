"""Follow-up questions: a fact is asked only if its answer changes the result.

Every unknown fact the evaluation consulted is tried as True and as False; if either answer
changes a vaccine's status, date, permission, coverage or referral, the question is kept.
Safety facts come first, then indications, then details.
"""

from collections.abc import Callable

from engine import facts as F
from engine.outcome import Outcome
from engine.rulebook import RuleBook

PRIORITY = {
    F.PREGNANT: 1,
    F.IMMUNODEFICIENCY: 1,
    F.AUTOIMMUNE: 1,
    F.ANAPHYLAXIS: 1,
    F.CHRONIC_DISEASE: 2,
    F.RISK_CONTACT: 2,
    F.INFANT_CONTACT: 2,
    F.RSV_HIGH_RISK: 2,
    F.RSV_VERY_HIGH_RISK: 2,
    F.TBE_RISK_AREA: 2,
}
DETAIL = 3


def signature(out: Outcome) -> tuple:
    return (
        out.status,
        out.due_date,
        out.permission,
        out.coverage,
        tuple(out.doctor_reasons),
        out.indicated,
    )


def questions(
    run: Callable[[dict[str, bool]], dict[str, Outcome]],
    answers: dict[str, bool],
    current: dict[str, Outcome],
) -> list[tuple[str, int, list[str]]]:
    """(fact, priority, affected vaccines) for every fact worth asking, most important first."""
    asked = sorted(set().union(*(o.asked for o in current.values())) - answers.keys())
    found = []
    for fact in asked:
        now = {v: signature(o) for v, o in current.items()}
        changed: set[str] = set()
        for value in (True, False):
            other = run({**answers, fact: value})
            changed |= {v for v, o in other.items() if signature(o) != now.get(v)}
        if changed:
            affected = [v for v in current if v in changed]
            found.append((fact, PRIORITY.get(fact, DETAIL), affected))
    return sorted(found, key=lambda q: (q[1], q[0]))


def checklist(book: RuleBook, fact: str) -> tuple[list[str], str | None]:
    """The conditions a question is about, from the rule that lists them for `fact`, and the
    citation of that list; ([], None) for a plain yes/no question."""
    for rule in book.rules.values():
        if rule.params.get("fact") == fact and rule.params.get("conditions"):
            return list(rule.params["conditions"]), f"{rule.id}:0"
    return [], None
