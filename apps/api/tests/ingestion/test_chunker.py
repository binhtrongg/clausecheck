"""Chunker rules: one article per chunk, long articles split by clause, headings kept."""

import dataclasses
from pathlib import Path
from typing import Any

from ingestion.chunker import build_chunks
from ingestion.law_parser import parse
from ingestion.law_pdf import read_pdf

RAW_PDF = Path(__file__).resolve().parents[4] / "data/laws/raw/18-vbhn-vpqh-2026.pdf"


def _article(no: int, clauses: list[dict[str, Any]], **extra: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "article_no": no,
        "article_title": f"Tiêu đề {no}",
        "chapter": "Chương I: NHỮNG QUY ĐỊNH CHUNG",
        "section": None,
        "text": "",
        "clauses": clauses,
        "footnote_refs": [],
        "amendments": [],
        "refs": [],
    }
    base.update(extra)
    return base


def _clause(no: str, text: str, amendments: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return {
        "clause_no": no,
        "text": text,
        "points": [],
        "footnote_refs": [],
        "amendments": amendments or [],
    }


def test_short_article_is_one_chunk_with_heading() -> None:
    art = _article(1, [_clause("1", "Nội dung ngắn.")])
    chunks = build_chunks([art], law_id="lao-dong-2019")
    assert len(chunks) == 1
    chunk = chunks[0]
    assert chunk.chunk_id == "lao-dong-2019:1"
    assert chunk.clause_no is None and chunk.parent_id is None
    assert chunk.text.startswith("Chương I: NHỮNG QUY ĐỊNH CHUNG\nĐiều 1. Tiêu đề 1")
    assert "1. Nội dung ngắn." in chunk.text


def test_long_article_splits_by_clause_with_parent_id() -> None:
    long_text = "x" * 600
    art = _article(
        2,
        [_clause("1", long_text), _clause("2", long_text), _clause("3", long_text)],
        text="Lời dẫn của điều.",
    )
    chunks = build_chunks([art], law_id="lao-dong-2019", max_chars=1000)
    assert [c.chunk_id for c in chunks] == [
        "lao-dong-2019:2:1",
        "lao-dong-2019:2:2",
        "lao-dong-2019:2:3",
    ]
    assert all(c.parent_id == "lao-dong-2019:2" for c in chunks)
    assert [c.clause_no for c in chunks] == ["1", "2", "3"]
    # Article lead-in goes with the first clause only, and every chunk keeps the heading.
    assert "Lời dẫn của điều." in chunks[0].text and "Lời dẫn của điều." not in chunks[1].text
    assert all("Điều 2. Tiêu đề 2" in c.text for c in chunks)


def test_references_are_found_in_chunk_text() -> None:
    art = _article(
        3, [_clause("1", "Theo Điều 36 của Bộ luật này và Điều 328 của Bộ luật Tố tụng.")]
    )
    (chunk,) = build_chunks([art], law_id="lao-dong-2019")
    assert chunk.refs == [36]


def test_pending_amendment_is_attached_to_affected_article() -> None:
    art = _article(112, [_clause("1", "Nội dung.")])
    (chunk,) = build_chunks([art], law_id="lao-dong-2019", pending={112: ["52/2026/QH16"]})
    assert chunk.pending_amendments == ["52/2026/QH16"]


def test_clause_amendment_stays_with_its_clause_when_split() -> None:
    amend = {"footnote_no": 44, "raw_text": "...", "amending_law": None, "effective_dates": []}
    long_text = "x" * 600
    art = _article(4, [_clause("1", long_text, [amend]), _clause("2", long_text)])
    chunks = build_chunks([art], law_id="lao-dong-2019", max_chars=1000)
    assert chunks[0].amended_by == [amend]
    assert chunks[1].amended_by == []


def test_real_articles_produce_complete_chunks() -> None:
    content = read_pdf(RAW_PDF)
    articles, _, _ = parse(content.body_lines, content.footnotes)
    records = [dataclasses.asdict(a) for a in articles]
    chunks = build_chunks(records, law_id="lao-dong-2019")

    assert len({c.chunk_id for c in chunks}) == len(chunks)  # ids are unique
    assert {c.article_no for c in chunks} == set(range(1, 221))  # no article is lost
    assert all(c.text.strip() for c in chunks)
    split_articles = {c.parent_id for c in chunks if c.parent_id}
    assert len(split_articles) == 29  # chunk text incl. heading; see MAX_CHUNK_CHARS
