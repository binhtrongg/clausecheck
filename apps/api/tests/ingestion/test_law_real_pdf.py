"""End-to-end checks on the official consolidated Labour Code PDF stored in the repo."""

import dataclasses
from collections.abc import Iterator
from pathlib import Path

import pytest

from ingestion.law_parser import Amendment, Article, parse
from ingestion.law_pdf import PdfContent, read_pdf
from ingestion.quality import run_checks

ParsedLaw = tuple[PdfContent, list[Article], list[Amendment], list[int]]

RAW_PDF = Path(__file__).resolve().parents[4] / "data/laws/raw/18-vbhn-vpqh-2026.pdf"


@pytest.fixture(scope="module")
def parsed() -> Iterator[tuple[PdfContent, list[Article], list[Amendment], list[int]]]:
    content = read_pdf(RAW_PDF)
    articles, amendments, unattached = parse(content.body_lines, content.footnotes)
    yield content, articles, amendments, unattached


def test_pdf_has_expected_articles_and_chapters(parsed: ParsedLaw) -> None:
    _, articles, _, _ = parsed
    assert len(articles) == 220
    assert len({a.chapter for a in articles if a.chapter}) == 17


def test_quality_checks_pass_on_real_text(parsed: ParsedLaw) -> None:
    content, articles, _, _ = parsed
    records = [dataclasses.asdict(a) for a in articles]
    report = run_checks(records, set(content.footnotes))
    assert report.failures == []


def test_footnote_44_is_on_clause_1_of_article_139(parsed: ParsedLaw) -> None:
    _, articles, _, _ = parsed
    clause = next(a for a in articles if a.article_no == 139).clauses[0]
    assert clause.clause_no == "1"
    assert clause.footnote_refs == [44]
    assert clause.amendments[0].effective_dates == ["2026-07-01"]


def test_every_footnote_has_a_marker_except_the_preamble(parsed: ParsedLaw) -> None:
    content, articles, _, unattached = parsed
    marked = {n for a in articles for n in a.footnote_refs}
    marked |= {n for a in articles for c in a.clauses for n in c.footnote_refs}
    assert marked == set(content.footnotes) - {1}
    assert unattached == [1]


def test_every_clause_and_point_text_appears_verbatim_in_the_pdf(parsed: ParsedLaw) -> None:
    # Guards against text being lost or invented by the parser.
    import re

    content, articles, _, _ = parsed
    body = " ".join(
        " ".join(re.sub(r"\[\[FN:\d+\]\]", " ", ln).split()) for ln in content.body_lines
    )
    missing: list[str] = []
    for art in articles:
        pieces = (
            [art.text]
            + [c.text for c in art.clauses]
            + [p.text for c in art.clauses for p in c.points]
        )
        missing += [piece[:60] for piece in pieces if piece and piece not in body]
    assert missing == []
