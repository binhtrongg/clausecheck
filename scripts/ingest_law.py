"""Extract and parse the consolidated Labour Code from the official PDF.

Run from the repo root:
    uv run --project apps/api python scripts/ingest_law.py

Input:  data/laws/raw/18-vbhn-vpqh-2026.pdf (unmodified official file, see SOURCE.md)
Output: data/laws/parsed/articles.jsonl  (one JSON object per article)
        data/laws/parsed/text.txt        (cleaned text, for review)

Structure is validated sequentially: article, clause and point numbers must follow each
other, so a cross-reference such as "theo Điều 36" is never taken for a heading.
Footnote markers glued to clause numbers (e.g. "1.44" = clause 1 + footnote 44) are split
off using the same sequential check.
"""

from __future__ import annotations

import json
import re
import sys
import unicodedata
from dataclasses import asdict, dataclass, field
from pathlib import Path

from pypdf import PdfReader

ROOT = Path(__file__).resolve().parent.parent
RAW_PDF = ROOT / "data/laws/raw/18-vbhn-vpqh-2026.pdf"
OUT_DIR = ROOT / "data/laws/parsed"

PAGE_HEADER = re.compile(r"^\s*CÔNG BÁO/Số 131/Ngày 28-02-2026\s+\d+\s*$")
CHAPTER = re.compile(r"^\s*Chương\s+([IVXLCDM]+)\s*$")
SECTION = re.compile(r"^\s*Mục\s+(\d+)\s*$")
ARTICLE = re.compile(r"^\s*Điều\s+(\d+)\.\s*(.*?)\s*$")
CLAUSE = re.compile(r"^\s*(\d+)\.(?:(\d{1,3})(?=\s))?\s*(.*)$")
POINT = re.compile(r"^\s*([a-zđ])\)\s*(.*)$")
# A footnote line: a number, a space, then text that does not start with a lowercase word.
# Footnote lines we can identify with confidence. Other number-led lines are body text
# (wrapped clauses such as "02 bản, người lao động...") and are kept.
FOOTNOTE = re.compile(
    r"^\s*\d{1,3}\s+(?:\d{1,3}\s+)?(?:Luật|Nghị|Khoản này|Điểm này|Điều này|"
    r"Điều \d+ của Luật|Điều \d+ của Bộ luật)"
)
# Lines that look like footnote continuations but cannot be told apart from body text.
FOOTNOTE_SUSPECT = re.compile(
    r"^\s*\d{1,3}\s+(?:\S+\s+){0,4}(?:của Bộ luật|của Luật|này)"
)
CROSS_REF = re.compile(
    r"Điều\s+(\d+)((?:\s+(?:của|trong)\s+(?:Bộ luật|Luật)[^,;:.]*)?)"
)
INTERNAL_MARK = re.compile(
    r"này|Lao động"
)  # "của Bộ luật này" or "của Bộ luật Lao động"


@dataclass
class Point:
    letter: str
    text: str


@dataclass
class Clause:
    clause_no: int
    text: str
    footnote_refs: list[int] = field(default_factory=list)
    points: list[Point] = field(default_factory=list)


@dataclass
class Article:
    article_no: int
    article_title: str
    chapter: str | None
    section: str | None
    clauses: list[Clause] = field(default_factory=list)
    text: str = ""  # article body when it has no clauses
    refs: list[int] = field(default_factory=list)


def extract_lines(pdf_path: Path) -> tuple[list[str], list[str]]:
    """Return (body lines, footnote lines) with page headers and blanks removed."""
    reader = PdfReader(str(pdf_path))
    body: list[str] = []
    footnotes: list[str] = []
    for page in reader.pages:
        for raw in (page.extract_text() or "").splitlines():
            line = unicodedata.normalize("NFC", raw).replace(" ", " ").strip()
            if not line or PAGE_HEADER.match(line):
                continue
            body.append(line)
    return body, footnotes


def _is_caps(line: str) -> bool:
    letters = [c for c in line if c.isalpha()]
    return bool(letters) and all(c.isupper() for c in letters)


def _clean_title(title: str) -> str:
    """Drop a footnote number glued to the end of a heading ("HÀNH66" -> "HÀNH")."""
    return re.sub(r"(?<=[A-ZÀ-Ỹ])\d{1,3}$", "", " ".join(title.split())).strip()


def parse(lines: list[str]) -> tuple[list[Article], list[str], list[str]]:
    articles: list[Article] = []
    current: Article | None = None
    clause: Clause | None = None
    point: Point | None = None
    chapter: str | None = None
    section: str | None = None
    expected_article = 1
    expected_clause = 1
    expected_point = "a"
    dropped_footnotes: list[str] = []
    suspect_lines: list[str] = []
    # (kind, label, title lines so far) while a chapter or section heading is open
    pending: tuple[str, str, list[str]] | None = None

    for line in lines:
        if pending is not None:
            kind, label, parts = pending
            if not parts or _is_caps(line):
                parts.append(line)  # multi-line heading titles are all capitals
                continue
            title = _clean_title(" ".join(parts))
            if kind == "chapter":
                chapter = f"Chương {label}: {title}"
                section = None  # a new chapter resets the section
            else:
                section = f"Mục {label}: {title}"
            pending = None

        if m := CHAPTER.match(line):
            pending = ("chapter", m.group(1), [])
            continue
        if m := SECTION.match(line):
            pending = ("section", m.group(1), [])
            continue

        if (m := ARTICLE.match(line)) and int(m.group(1)) == expected_article:
            current = Article(
                article_no=expected_article,
                article_title=m.group(2),
                chapter=chapter,
                section=section,
            )
            articles.append(current)
            expected_article += 1
            expected_clause = 1
            clause = None
            point = None
            continue

        if current is None:
            continue  # preamble before Điều 1

        if (m := CLAUSE.match(line)) and int(m.group(1)) == expected_clause:
            clause = Clause(clause_no=expected_clause, text=m.group(3))
            if m.group(2) is not None:
                clause.footnote_refs.append(int(m.group(2)))
            current.clauses.append(clause)
            expected_clause += 1
            expected_point = "a"
            point = None
            continue

        if (
            (m := POINT.match(line))
            and clause is not None
            and m.group(1) == expected_point
        ):
            point = Point(letter=m.group(1), text=m.group(2))
            clause.points.append(point)
            expected_point = chr(ord(expected_point) + 1)
            continue

        if FOOTNOTE.match(line):
            dropped_footnotes.append(line)
            continue
        if FOOTNOTE_SUSPECT.match(line):
            suspect_lines.append(line)

        # Continuation of the current point, clause or article body.
        if point is not None:
            point.text += " " + line
        elif clause is not None:
            clause.text += " " + line
        else:
            current.text += " " + line

    for art in articles:
        art.article_title = art.article_title.strip()
        art.refs = sorted(
            {
                int(num)
                for num, tail in CROSS_REF.findall(_article_full_text(art))
                if not tail or INTERNAL_MARK.search(tail)  # skip refs to other laws
            }
        )
        for c in art.clauses:
            c.text = " ".join(c.text.split())
            for p in c.points:
                p.text = " ".join(p.text.split())
        art.text = " ".join(art.text.split())
    return articles, dropped_footnotes, suspect_lines


def _article_full_text(art: Article) -> str:
    parts = [art.article_title, art.text]
    for c in art.clauses:
        parts.append(c.text)
        parts.extend(p.text for p in c.points)
    return " ".join(parts)


def main() -> int:
    if not RAW_PDF.exists():
        print(f"missing source file: {RAW_PDF}", file=sys.stderr)
        return 1
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    lines, _ = extract_lines(RAW_PDF)
    articles, dropped, suspect = parse(lines)

    (OUT_DIR / "text.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    with (OUT_DIR / "articles.jsonl").open("w", encoding="utf-8") as fh:
        for art in articles:
            fh.write(json.dumps(asdict(art), ensure_ascii=False) + "\n")

    print(f"articles parsed: {len(articles)}")
    print(f"footnote lines dropped: {len(dropped)}")
    review = OUT_DIR / "review_suspect_lines.txt"
    review.write_text("\n".join(suspect) + "\n", encoding="utf-8")
    print(
        f"suspect lines kept as body text (review by hand): {len(suspect)} -> {review}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
