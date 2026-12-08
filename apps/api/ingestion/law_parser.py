"""Parse body lines of a consolidated Vietnamese law into articles, clauses and points.

Input: body lines from ingestion.law_pdf (footnote markers appear as [[FN:n]]) and the
footnote texts keyed by number.

Structure is checked sequentially: article numbers, clause numbers and point letters must
follow each other. A cross-reference such as "theo Điều 36" is therefore never taken for a
heading, and a line that breaks the sequence is kept as text instead of starting a new unit.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

MARKER = re.compile(r"\[\[FN:(\d+)\]\]")
CHAPTER = re.compile(r"^Chương\s+([IVXLCDM]+)$")
SECTION = re.compile(r"^Mục\s+(\d+)$")
ARTICLE = re.compile(r"^Điều\s+(\d+)\.\s*(.*)$")
CLAUSE = re.compile(r"^(\d+)([a-z]?)\.\s*(.*)$")
POINT = re.compile(r"^([a-zđ])\)\s*(.*)$")
# Vietnamese point letters skip f, j, w, z; đ follows d.
POINT_ORDER = "abcdđeghiklmnopqrstuvxy"
CROSS_REF = re.compile(r"Điều\s+(\d+)((?:\s+(?:của|trong)\s+(?:Bộ luật|Luật)[^,;:.]*)?)")
INTERNAL_MARK = re.compile(r"này|Lao động")  # "của Bộ luật này" or "của Bộ luật Lao động"
AMENDING_LAW = re.compile(
    r"((?:Bộ luật|Luật|Nghị quyết|Nghị định) [^,]*? số\s+\d+/\d{4}/[A-Za-z0-9\-]+)"
)
EFFECTIVE = re.compile(
    r"có hiệu lực (?:thi hành )?kể từ ngày (\d{1,2}) tháng (\d{1,2}) năm (\d{4})"
)


@dataclass
class Amendment:
    """One footnote that records an amendment. Effective dates may be conditional or several,
    so they are a list (empty means none was stated), not a single date."""

    footnote_no: int
    raw_text: str
    amending_law: str | None
    effective_dates: list[str] = field(default_factory=list)
    # "clause": marker on a numbered clause; "article": on the article heading;
    # "chapter": on a chapter or section heading, so it applies to the chapter, not only to
    # the article that follows it.
    scope: str = "clause"


@dataclass
class Point:
    letter: str
    text: str


@dataclass
class Clause:
    clause_no: str  # "1", "8a": a letter suffix marks a clause inserted by an amendment
    text: str
    points: list[Point] = field(default_factory=list)
    footnote_refs: list[int] = field(default_factory=list)
    amendments: list[Amendment] = field(default_factory=list)


@dataclass
class Article:
    article_no: int
    article_title: str
    chapter: str | None
    section: str | None
    text: str = ""  # body text when the article has no numbered clauses
    clauses: list[Clause] = field(default_factory=list)
    footnote_refs: list[int] = field(default_factory=list)
    amendments: list[Amendment] = field(default_factory=list)  # footnotes on the heading
    refs: list[int] = field(default_factory=list)


def clean_title(title: str) -> str:
    """Remove a footnote number glued to a heading ("HÀNH66" -> "HÀNH")."""
    return re.sub(r"(?<=[A-ZÀ-Ỹ])\d{1,3}$", "", " ".join(title.split())).strip()


def is_caps(line: str) -> bool:
    letters = [c for c in line if c.isalpha()]
    return bool(letters) and all(c.isupper() for c in letters)


def _split_markers(line: str) -> tuple[str, list[int]]:
    """Return the line without [[FN:n]] tokens and the footnote numbers it carried."""
    numbers = [int(m) for m in MARKER.findall(line)]
    cleaned = " ".join(MARKER.sub(" ", line).split())
    return cleaned, numbers


def _accept_clause(num: int, suffix: str, last: Clause | None, expected: int) -> bool:
    """A plain clause must be the next number. A suffixed clause ("8a") must follow the
    clause it extends ("8" then "8a") or open the sequence at the expected number."""
    if suffix == "":
        return num == expected
    if last is None:
        return False
    if last.clause_no == str(num):  # first suffix after its base number
        return suffix == "a"
    prev_base, prev_suffix = re.match(r"(\d+)([a-z]?)$", last.clause_no).groups()  # type: ignore[union-attr]
    return int(prev_base) == num and prev_suffix != "" and suffix == chr(ord(prev_suffix) + 1)


def parse(
    body_lines: list[str], footnotes: dict[int, str]
) -> tuple[list[Article], list[Amendment], list[int]]:
    """Return (articles, amendments, unattached_footnote_numbers)."""
    articles: list[Article] = []
    amendments_by_no: dict[int, Amendment] = {}
    unattached: list[int] = []

    current: Article | None = None
    clause: Clause | None = None
    point: Point | None = None
    chapter: str | None = None
    section: str | None = None
    expected_article = 1
    expected_clause = 1
    expected_point = 0
    pending_markers: list[int] = []  # footnotes on chapter/section headings, go to next article
    heading_nos: set[int] = set()  # footnotes that sit on a chapter or section heading
    pending_heading: tuple[str, str, list[str]] | None = None

    for raw in body_lines:
        line, markers = _split_markers(raw)

        if pending_heading is not None:
            kind, label, parts = pending_heading
            if not parts or is_caps(line):
                parts.append(line)
                pending_markers.extend(markers)
                heading_nos.update(markers)
                continue
            title = clean_title(" ".join(parts))
            if kind == "chapter":
                chapter = f"Chương {label}: {title}"
                section = None  # a new chapter resets the section
            else:
                section = f"Mục {label}: {title}"
            pending_heading = None

        if m := CHAPTER.match(line):
            pending_heading = ("chapter", m.group(1), [])
            pending_markers.extend(markers)
            heading_nos.update(markers)
            continue
        if m := SECTION.match(line):
            pending_heading = ("section", m.group(1), [])
            pending_markers.extend(markers)
            heading_nos.update(markers)
            continue

        if (m := ARTICLE.match(line)) and int(m.group(1)) == expected_article:
            current = Article(
                article_no=expected_article,
                article_title=clean_title(m.group(2)),
                chapter=chapter,
                section=section,
                footnote_refs=pending_markers + markers,
            )
            pending_markers = []
            articles.append(current)
            expected_article += 1
            expected_clause = 1
            expected_point = 0
            clause = None
            point = None
            continue

        if current is None:
            continue  # preamble before Điều 1; its footnote markers are reported as unattached

        if (m := CLAUSE.match(line)) and _accept_clause(
            int(m.group(1)), m.group(2), clause, expected_clause
        ):
            num, suffix = int(m.group(1)), m.group(2)
            clause = Clause(clause_no=f"{num}{suffix}", text=m.group(3), footnote_refs=markers)
            current.clauses.append(clause)
            if suffix == "":
                expected_clause = num + 1
            point = None
            expected_point = 0
            continue

        if (m := POINT.match(line)) and clause is not None:
            letter = m.group(1)
            if expected_point < len(POINT_ORDER) and letter == POINT_ORDER[expected_point]:
                point = Point(letter=letter, text=m.group(2))
                clause.points.append(point)
                expected_point += 1
                clause.footnote_refs.extend(markers)
                continue

        # Continuation of the current point, clause or article body.
        if point is not None:
            point.text += " " + line
        elif clause is not None:
            clause.text += " " + line
        else:
            current.text += " " + line
        if markers:
            if clause is not None:
                clause.footnote_refs.extend(markers)
            else:
                current.footnote_refs.extend(markers)

    unattached.extend(pending_markers)

    for art in articles:
        art.article_title = art.article_title.strip()
        art.text = " ".join(art.text.split())
        for c in art.clauses:
            c.text = " ".join(c.text.split())
            for p in c.points:
                p.text = " ".join(p.text.split())
        art.refs = find_refs(_article_full_text(art))

    for art in articles:
        for number in art.footnote_refs:
            _amendment(amendments_by_no, footnotes, number)
        for c in art.clauses:
            for number in c.footnote_refs:
                amend = _amendment(amendments_by_no, footnotes, number)
                if amend is not None:
                    c.amendments.append(amend)

    for art in articles:
        for number in art.footnote_refs:
            amend = _amendment(amendments_by_no, footnotes, number)
            if amend is not None:
                amend.scope = "chapter" if number in heading_nos else "article"
                art.amendments.append(amend)
    # Footnotes outside any article (the preamble) still get a record.
    for number in footnotes:
        _amendment(amendments_by_no, footnotes, number)

    attached = {n for a in articles for n in a.footnote_refs}
    attached |= {n for a in articles for c in a.clauses for n in c.footnote_refs}
    unattached.extend(sorted(set(footnotes) - attached - set(unattached)))
    return articles, list(amendments_by_no.values()), sorted(set(unattached))


def _amendment(
    store: dict[int, Amendment], footnotes: dict[int, str], number: int
) -> Amendment | None:
    if number not in footnotes:
        return None
    if number not in store:
        text = footnotes[number]
        law = AMENDING_LAW.search(text)
        dates = [f"{int(y):04d}-{int(m):02d}-{int(d):02d}" for d, m, y in EFFECTIVE.findall(text)]
        store[number] = Amendment(
            footnote_no=number,
            raw_text=text,
            amending_law=law.group(1) if law else None,
            effective_dates=dates,
        )
    return store[number]


def find_refs(text: str) -> list[int]:
    """Article numbers this text cites in this law. References to other laws are skipped."""
    return sorted(
        {
            int(num)
            for num, tail in CROSS_REF.findall(text)
            if not tail or INTERNAL_MARK.search(tail)
        }
    )


def _article_full_text(art: Article) -> str:
    parts = [art.article_title, art.text]
    for c in art.clauses:
        parts.append(c.text)
        parts.extend(p.text for p in c.points)
    return " ".join(parts)
