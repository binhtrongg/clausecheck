"""Citations in the fixed form the prompt asks for: [Điều 25] or [Điều 25, khoản 2]."""

import re
from dataclasses import dataclass

_CITATION = re.compile(
    r"\[\s*Điều\s+(\d+)(?:\s*,\s*khoản\s+(\d+[a-zđ]?))?(?:\s*,\s*điểm\s+[a-zđ])?\s*\]",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Citation:
    article_no: int
    clause_no: str | None


def find_citations(text: str) -> list[Citation]:
    """Unique citations in order of first appearance."""
    found = (Citation(int(m[1]), m[2]) for m in _CITATION.finditer(text))
    return list(dict.fromkeys(found))
