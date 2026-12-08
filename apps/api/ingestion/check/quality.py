"""Structural and text checks for parsed law records (dicts loaded from articles.jsonl)."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from ingestion.parse.parser import POINT_ORDER

EXPECTED_ARTICLES = 220
EXPECTED_CHAPTERS = 17
LEFTOVER_HEADER = re.compile(r"CÔNG BÁO/Số|\[\[FN:")
CLAUSE_LABEL = re.compile(r"^(\d+)([a-z]?)$")


@dataclass
class Report:
    failures: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.failures


def _texts(article: Mapping[str, Any]) -> Iterable[str]:
    yield article["article_title"]
    yield article["text"]
    for c in article["clauses"]:
        yield c["text"]
        for p in c["points"]:
            yield p["text"]


def _check_clause_labels(article_no: int, clauses: list[Mapping[str, Any]], r: Report) -> None:
    expected = 1
    last_base: int | None = None
    for c in clauses:
        m = CLAUSE_LABEL.match(c["clause_no"])
        if not m:
            r.failures.append(f"Điều {article_no}: bad clause label {c['clause_no']!r}")
            continue
        base, suffix = int(m.group(1)), m.group(2)
        if suffix == "":
            if base != expected:
                r.failures.append(f"Điều {article_no}: clause {base} found, expected {expected}")
            expected = base + 1
        else:
            if base != last_base and base != expected - 1:
                r.failures.append(
                    f"Điều {article_no}: inserted clause {c['clause_no']} has no base"
                )
        last_base = base


def _check_points(article_no: int, c: Mapping[str, Any], r: Report) -> None:
    letters = [p["letter"] for p in c["points"]]
    if letters != list(POINT_ORDER[: len(letters)]):
        r.failures.append(
            f"Điều {article_no} khoản {c['clause_no']}: points out of order {letters}"
        )


def run_checks(articles: Sequence[Mapping[str, Any]], footnote_numbers: set[int]) -> Report:
    r = Report()

    numbers = [a["article_no"] for a in articles]
    if len(articles) != EXPECTED_ARTICLES:
        r.failures.append(f"article count {len(articles)} != {EXPECTED_ARTICLES}")
    if numbers != list(range(1, len(numbers) + 1)):
        r.failures.append("article numbers are not 1..N in order")

    chapters = {a["chapter"] for a in articles if a["chapter"]}
    if len(chapters) != EXPECTED_CHAPTERS:
        r.failures.append(f"chapter count {len(chapters)} != {EXPECTED_CHAPTERS}")

    marker_refs: set[int] = set()
    for a in articles:
        no = a["article_no"]
        if not a["article_title"].strip():
            r.failures.append(f"Điều {no}: empty title")
        if not a["clauses"] and not a["text"].strip():
            r.failures.append(f"Điều {no}: no clauses and no body text")
        _check_clause_labels(no, a["clauses"], r)
        for c in a["clauses"]:
            if not c["text"].strip():
                r.failures.append(f"Điều {no} khoản {c['clause_no']}: empty text")
            for p in c["points"]:
                if not p["text"].strip():
                    r.failures.append(f"Điều {no} khoản {c['clause_no']} điểm {p['letter']}: empty")
            _check_points(no, c, r)
            marker_refs.update(c["footnote_refs"])
        marker_refs.update(a["footnote_refs"])

        for text in _texts(a):
            if LEFTOVER_HEADER.search(text):
                r.failures.append(f"Điều {no}: header or marker leaked into text")
                break
            if unicodedata.normalize("NFC", text) != text:
                r.warnings.append(f"Điều {no}: text not NFC-normalized")
                break

        for am in [x for c in a["clauses"] for x in c["amendments"]] + a["amendments"]:
            if not am["amending_law"]:
                r.warnings.append(
                    f"Điều {no} footnote {am['footnote_no']}: amending law not parsed"
                )

    if marker_refs - footnote_numbers:
        r.failures.append(
            f"markers without footnote text: {sorted(marker_refs - footnote_numbers)}"
        )
    unused = footnote_numbers - marker_refs
    if unused:
        r.warnings.append(f"footnotes with no marker in the article body: {sorted(unused)}")

    unresolved = sorted(
        {ref for a in articles for ref in a["refs"] if not 1 <= ref <= EXPECTED_ARTICLES}
    )
    if unresolved:
        r.warnings.append(f"references outside 1..{EXPECTED_ARTICLES}: {unresolved}")
    return r
