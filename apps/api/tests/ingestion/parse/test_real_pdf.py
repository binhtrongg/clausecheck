"""End-to-end checks on the official consolidated Labour Code PDF stored in the repo."""

import dataclasses
import re
from collections.abc import Iterator

import pytest

from ingestion.check.quality import run_checks
from ingestion.extract.pdf import PdfContent, read_pdf
from ingestion.parse.model import Amendment, Article
from ingestion.parse.parser import parse
from ingestion.paths import RAW_LAW_PDF

MARKER_PATTERN = re.compile(r"\[\[FN:\d+\]\]")
ParsedLaw = tuple[PdfContent, list[Article], list[Amendment], list[int]]


@pytest.fixture(scope="module")
def parsed() -> Iterator[tuple[PdfContent, list[Article], list[Amendment], list[int]]]:
    content = read_pdf(RAW_LAW_PDF)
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


def test_wrapped_titles_and_quoted_amendments_in_real_articles(parsed: ParsedLaw) -> None:
    _, articles, _, _ = parsed
    by_no = {a.article_no: a for a in articles}
    assert by_no[36].article_title == (
        "Quyền đơn phương chấm dứt hợp đồng lao động của người sử dụng lao động"
    )
    assert by_no[219].article_title == (
        "Sửa đổi, bổ sung một số điều của các luật có liên quan đến lao động"
    )
    assert [c.clause_no for c in by_no[219].clauses] == ["1", "2"]
    assert by_no[219].refs == []
    # No article title should be left as a fragment that starts in lowercase.
    assert [a.article_no for a in articles if a.article_title[:1].islower()] == []


def test_quoted_amendment_text_of_article_219_is_not_lost(parsed: ParsedLaw) -> None:
    # Bug: the quoted provisions (about 7000 characters) were dropped from Điều 219.
    content, articles, _, _ = parsed
    by_no = {a.article_no: a for a in articles}
    body = _normalise(" ".join(_body_between(content.body_lines, "Điều 219.", "Điều 220.")))
    art = by_no[219]
    rebuilt = [f"Điều {art.article_no}. {art.article_title}", art.text]
    for clause in art.clauses:
        rebuilt.append(f"{clause.clause_no}. {clause.text}")
        rebuilt.extend(f"{p.letter}) {p.text}" for p in clause.points)
    assert body == _normalise(" ".join(rebuilt))


def test_article_147_title_is_complete(parsed: ParsedLaw) -> None:
    _, articles, _, _ = parsed
    by_no = {a.article_no: a for a in articles}
    assert by_no[147].article_title == (
        "Công việc và nơi làm việc cấm sử dụng người lao động từ đủ 15 tuổi đến chưa đủ 18 tuổi"
    )


def _normalise(text: str) -> str:
    return " ".join(MARKER_PATTERN.sub(" ", text).split())


def _body_between(lines: list[str], start: str, end: str) -> list[str]:
    """Body lines from the heading that starts with `start` up to (not including) `end`."""
    first = next(i for i, line in enumerate(lines) if line.startswith(start))
    last = next(i for i, line in enumerate(lines) if i > first and line.startswith(end))
    return lines[first:last]
