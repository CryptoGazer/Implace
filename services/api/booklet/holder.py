"""Do all photos come from one booklet? The holder's name, compared across photos. Also the
holder's sex as the personal-data page states it (sex_of), and the canton of the address's town
(canton_of): only the canton leaves the reader, never the town or the street.

The risk it covers: photos of two booklets in one upload (a couple's booklets on the counter),
whose doses would otherwise be read as one person's history.

The name is read only for this check. It lives in memory for the request, is compared here
and dropped: never returned to the screen, logged or stored. Only the personal-data page shows
it, so the check catches two such pages with different names; a photo without a name (the dose
pages) is never flagged. Spelling noise in a handwritten name (Meier / Meyer) is not a different
person, nor is a name shown in full on one photo and in part (surname only) on another.
"""

from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher

from llm.glossary import find

SIMILAR = 0.8  # token similarity that still counts as the same word (Meier / Meyer)
GERMAN = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})
# Field labels the model may copy along with the name (DE / FR / IT / EN).
LABELS = {"name", "vorname", "nachname", "nom", "prenom", "cognome", "nome", "surname"}


def words(name: str | None) -> list[str]:
    """Comparable words of a name; illegible words ('?') and initials are left out."""
    if not name:
        return []
    text = unicodedata.normalize("NFKD", name.casefold().translate(GERMAN))
    text = "".join(c for c in text if not unicodedata.combining(c))
    out = []
    for word in re.split(r"[^\w?]+", text):
        if len(word) >= 2 and "?" not in word and word not in LABELS and not word.isdigit():
            out.append(word)
    return out


def _alike(a: str, b: str) -> bool:
    return a == b or SequenceMatcher(None, a, b).ratio() >= SIMILAR


def same_person(a: list[str], b: list[str]) -> bool:
    """True unless both names are known and differ: every word of the shorter name must be
    found (allowing spelling noise) in the longer one."""
    if not a or not b:
        return True
    short, long_ = sorted((a, b), key=len)
    return all(any(_alike(w, v) for v in long_) for w in short)


def warnings(names: list[tuple[int, str | None]]) -> list[str]:
    """(photo index, name as read) -> "name_differs:<photo>" for each photo whose name is not
    the one on the first photo that shows a name."""
    first: list[str] = []
    out = []
    for index, name in names:
        found = words(name)
        if not found:
            continue
        if not first:
            first = found
        elif not same_person(first, found):
            out.append(f"name_differs:{index}")
    return out


# The sex field of the personal-data page (Geschlecht / Sexe / Sesso), as written. Anything else
# ("x", "divers", an illegible mark) is not guessed: the question decides, or nobody does.
_SEX_WORDS = {
    "f": {"w", "f", "weiblich", "feminin", "femminile", "female", "frau", "femme", "donna"},
    "m": {"m", "mannlich", "maennlich", "masculin", "maschile", "male", "mann", "homme", "uomo"},
}
_SEX_LABELS = {"geschlecht", "sexe", "sesso", "sex"}


def _sex(raw: str | None) -> str | None:
    if not raw or "?" in raw:
        return None
    text = unicodedata.normalize("NFKD", raw.casefold())
    text = "".join(c for c in text if not unicodedata.combining(c))
    found = [w for w in re.split(r"[^a-z]+", text) if w and w not in _SEX_LABELS]
    if len(found) != 1:
        return None
    return next((sex for sex, names in _SEX_WORDS.items() if found[0] in names), None)


def sex_of(raws: list[str | None]) -> str | None:
    """'f' or 'm' when the photos that show the sex field agree on it, else None (bug 18:
    without it, a man was asked about a pregnancy). Only what is written, never from a name."""
    found = {_sex(raw) for raw in raws if raw and raw.strip()}
    return found.pop() if len(found) == 1 and None not in found else None


# The town of the address on the personal-data page, as written ("8003 Zürich"), turned into the
# canton of residence (bug 18: the address said Zürich, the engine still asked about stays in a
# TBE risk area). The glossary's table of canton names and towns decides (llm/glossary.py): a
# village it does not know gives no canton, so the engine asks as before; nothing is guessed.
_POSTCODE = re.compile(r"^\s*(?:CH\s*-\s*)?\d{4}\s+", re.IGNORECASE)


def _canton(raw: str | None) -> str | None:
    if not raw or "?" in raw:
        return None
    town = _POSTCODE.sub("", raw).strip()
    if town.casefold() == "zug":  # "im Zug" is the train in a question; here it is the town
        return "ZG"
    found = set(find(town, "*").cantons) if town else set()
    return found.pop() if len(found) == 1 else None


def canton_of(raws: list[str | None]) -> str | None:
    """The canton when the photos that show the address agree on it, else None."""
    found = {_canton(raw) for raw in raws if raw and raw.strip()}
    return found.pop() if len(found) == 1 and None not in found else None
