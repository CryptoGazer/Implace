"""Do all photos come from one booklet? The holder's name, compared across photos.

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
