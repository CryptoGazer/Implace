"""Historical products that cannot document a dose of a tracked series."""

import re

_EXCLUDED = {
    "zoster": re.compile(r"\bzostavax\b", re.I),
    "men_acwy": re.compile(r"\b(?:men[ -]?c|neisvac[ -]?c|menjugate)\b", re.I),
    "rsv": re.compile(r"\b(?:beyfortus|nirsevimab|enflonsia|clesrovimab)\b", re.I),
}


def eligible_antigens(product: str | None, antigens):
    return [
        code
        for code in antigens
        if code not in _EXCLUDED or not _EXCLUDED[code].search(product or "")
    ]
