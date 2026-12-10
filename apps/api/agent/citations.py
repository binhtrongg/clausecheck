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


_BRACKET = re.compile(r"\[[^\[\]]*\]")
_NUMBER = re.compile(r"Điều\s+(\d+)", re.IGNORECASE)


def bracketed_articles(text: str) -> list[int]:
    """Every article named inside square brackets, in any wording: "[Điều 46 và Điều 47]" is
    not the fixed form, but still reads as a citation."""
    numbers = (int(n) for bracket in _BRACKET.findall(text) for n in _NUMBER.findall(bracket))
    return list(dict.fromkeys(numbers))


def unverified_citations(text: str, known: set[int]) -> list[Citation]:
    """Citations of articles outside `known`, with the clause when the form gives one."""
    found = [c for c in find_citations(text) if c.article_no not in known]
    named = {c.article_no for c in found}
    found += [
        Citation(number, None)
        for number in bracketed_articles(text)
        if number not in known and number not in named
    ]
    return found
