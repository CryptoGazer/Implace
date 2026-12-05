"""Rule files: parameters and verbatim citations in YAML, logic in Python (option "A + tables").

Layout: `rules/documents.yaml` describes the source documents; every other `rules/*.yaml`
holds the rules of one vaccine:

    vaccine: dtp
    rules:
      - id: dtp.booster.interval_by_age_at_last_dose
        title: Booster interval depends on the age at the last dose
        params: {intervals: [{age_from: 16, age_to: 24, years: 10}, ...]}
        sources:
          - {doc: D01, page: 14, section: "1.4 a)", quote: "..."}
"""

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from contracts import Citation

RULES_DIR = Path(__file__).resolve().parents[1] / "rules"


def normalize(text: str) -> str:
    """Compare text, not layout: drop hyphens (line-break and soft) and collapse whitespace."""
    text = text.replace("­", "")  # soft hyphen
    text = re.sub(r"-[ \t]*\n\s*", "", text)  # "Auf-<newline>frischimpfung" -> "Auffrischimpfung"
    text = text.replace("-", "")  # a broken "dT-Impfungen" and an intact one compare equal
    return re.sub(r"\s+", " ", text).strip()


@dataclass(frozen=True)
class Document:
    id: str
    title: str
    version: str
    date: str
    file: str | None = None
    url: str | None = None


@dataclass(frozen=True)
class SourceQuote:
    doc: str
    quote: str
    page: int | None = None
    section: str | None = None


@dataclass(frozen=True)
class Rule:
    id: str
    vaccine: str
    title: str
    params: dict[str, Any] = field(default_factory=dict)
    sources: tuple[SourceQuote, ...] = ()


@dataclass
class RuleBook:
    documents: dict[str, Document]
    rules: dict[str, Rule]
    digest: str

    @classmethod
    def load(cls, directory: Path = RULES_DIR) -> "RuleBook":
        files = sorted(directory.glob("*.yaml"))
        # Everything that decides an answer goes into the snapshot id, cantonal rules included.
        inputs = files + sorted(directory.glob("*.json"))
        digest = hashlib.sha256(b"".join(f.read_bytes() for f in inputs)).hexdigest()[:8]
        docs_raw = yaml.safe_load((directory / "documents.yaml").read_text(encoding="utf-8"))
        documents = {k: Document(id=k, **v) for k, v in docs_raw.items()}
        rules: dict[str, Rule] = {}
        for f in files:
            if f.name == "documents.yaml":
                continue
            data = yaml.safe_load(f.read_text(encoding="utf-8"))
            for raw in data["rules"]:
                if raw["id"] in rules:
                    raise ValueError(f"duplicate rule id {raw['id']} in {f.name}")
                rules[raw["id"]] = Rule(
                    id=raw["id"],
                    vaccine=data["vaccine"],
                    title=raw["title"],
                    params=raw.get("params", {}),
                    sources=tuple(SourceQuote(**s) for s in raw.get("sources", [])),
                )
        return cls(documents=documents, rules=rules, digest=digest)

    def __getitem__(self, rule_id: str) -> Rule:
        return self.rules[rule_id]

    def params(self, rule_id: str) -> dict[str, Any]:
        return self.rules[rule_id].params

    def citations(self, rule_id: str) -> list[Citation]:
        """Citations of a rule; ids are `<rule_id>:<index>`."""
        out = []
        for i, s in enumerate(self.rules[rule_id].sources):
            doc = self.documents[s.doc]
            out.append(
                Citation(
                    id=f"{rule_id}:{i}",
                    doc=s.doc,
                    title=doc.title,
                    version=doc.version,
                    date=doc.date,
                    page=s.page,
                    section=s.section,
                    quote=s.quote,
                    url=doc.url,
                )
            )
        return out
