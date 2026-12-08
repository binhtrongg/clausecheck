"""Parse body lines of a consolidated Vietnamese law into articles, clauses and points.

Input: body lines from ingestion.extract.pdf (footnote markers appear as [[FN:n]]) and the
footnote texts keyed by number.

Structure is checked sequentially: article numbers, clause numbers and point letters must
follow each other, so a cross-reference such as "theo Điều 36" is never taken for a heading.
A line that breaks the sequence is kept as text. Quoted provisions of other laws are kept as
text too, but their numbering is never read as this law's structure.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from ingestion.parse.model import Amendment, Article, Clause, Point
from ingestion.parse.refs import build_amendment, find_refs

MARKER = re.compile(r"\[\[FN:(\d+)\]\]")
CHAPTER = re.compile(r"^Chương\s+([IVXLCDM]+)$")
SECTION = re.compile(r"^Mục\s+(\d+)$")
ARTICLE = re.compile(r"^Điều\s+(\d+)\.\s*(.*)$")
CLAUSE = re.compile(r"^(\d+)([a-z]?)\.\s*(.*)$")
POINT = re.compile(r"^([a-zđ])\)\s*(.*)$")
# A heading continuation may start with a number ("15 tuổi đến ..."), but a clause never has a
# space right after its number ("1. Cấm ...").
NUMBERED_TITLE_LINE = re.compile(r"^\d+\s+\S")
SUFFIXED_CLAUSE = re.compile(r"(\d+)([a-z]?)$")
# Vietnamese point letters skip f, j, w, z; đ follows d.
POINT_ORDER = "abcdđeghiklmnopqrstuvxy"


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
    previous = SUFFIXED_CLAUSE.match(last.clause_no)
    if previous is None:
        return False
    prev_base, prev_suffix = previous.groups()
    return int(prev_base) == num and prev_suffix != "" and suffix == chr(ord(prev_suffix) + 1)


@dataclass
class _PendingHeading:
    kind: str  # "chapter" or "section"
    label: str
    parts: list[str]


class _LawParser:
    """Reads body lines one at a time; each line is a heading, a unit start or text."""

    def __init__(self) -> None:
        self.articles: list[Article] = []
        self.amendments_by_no: dict[int, Amendment] = {}
        self.current: Article | None = None
        self.clause: Clause | None = None
        self.point: Point | None = None
        self.chapter: str | None = None
        self.section: str | None = None
        self.expected_article = 1
        self.expected_clause = 1
        self.expected_point = 0
        self.pending_markers: list[int] = []  # footnotes on chapter/section headings
        self.heading_nos: set[int] = set()  # footnotes on a chapter or section heading
        self.pending_heading: _PendingHeading | None = None
        self.title_open = False  # the last article heading may wrap onto following lines
        self.in_quote = False  # inside a quoted provision of another law

    def feed(self, raw: str) -> None:
        line, markers = _split_markers(raw)
        if (
            self._continue_title(line, markers)
            or self._quoted_text(line, markers)
            or self._continue_heading(line, markers)
            or self._start_heading(line, markers)
            or self._start_article(line, markers)
        ):
            return
        if self.current is None:
            return  # preamble before Điều 1; its footnote markers end up unattached
        if self._start_clause(line, markers) or self._start_point(line, markers):
            return
        self._append_text(line, markers)

    def _continue_title(self, line: str, markers: list[int]) -> bool:
        """A wrapped article title continues while it has no clause or body text yet."""
        if not self.title_open or self.current is None:
            return False
        starts_title = line[:1].islower() or NUMBERED_TITLE_LINE.match(line) is not None
        if line and starts_title and not self.current.clauses and not self.current.text:
            self.current.article_title = clean_title(f"{self.current.article_title} {line}")
            self.current.footnote_refs.extend(markers)
            return True
        self.title_open = False
        return False

    def _quoted_text(self, line: str, markers: list[int]) -> bool:
        """Lines of a quoted provision are kept as text, never read as structure."""
        if not self.in_quote and not line.startswith("“"):
            return False
        if not self.in_quote:
            self.in_quote = "”" not in line
        elif "”" in line:
            self.in_quote = False
        self._append_text(line, markers)
        return True

    def _continue_heading(self, line: str, markers: list[int]) -> bool:
        """Chapter and section titles may wrap; a title ends at the first line that is not
        all capitals (the next heading or the first body line)."""
        if self.pending_heading is None:
            return False
        heading = self.pending_heading
        if not heading.parts or is_caps(line):
            heading.parts.append(line)
            self.pending_markers.extend(markers)
            self.heading_nos.update(markers)
            return True
        title = clean_title(" ".join(heading.parts))
        if heading.kind == "chapter":
            self.chapter = f"Chương {heading.label}: {title}"
            self.section = None  # a new chapter resets the section
        else:
            self.section = f"Mục {heading.label}: {title}"
        self.pending_heading = None
        return False

    def _start_heading(self, line: str, markers: list[int]) -> bool:
        for kind, pattern in (("chapter", CHAPTER), ("section", SECTION)):
            if m := pattern.match(line):
                self.pending_heading = _PendingHeading(kind, m.group(1), [])
                self.pending_markers.extend(markers)
                self.heading_nos.update(markers)
                return True
        return False

    def _start_article(self, line: str, markers: list[int]) -> bool:
        m = ARTICLE.match(line)
        if m is None or int(m.group(1)) != self.expected_article:
            return False
        self.current = Article(
            article_no=self.expected_article,
            article_title=clean_title(m.group(2)),
            chapter=self.chapter,
            section=self.section,
            footnote_refs=self.pending_markers + markers,
        )
        self.pending_markers = []
        self.articles.append(self.current)
        self.title_open = True
        self.expected_article += 1
        self.expected_clause = 1
        self.expected_point = 0
        self.clause = None
        self.point = None
        return True

    def _start_clause(self, line: str, markers: list[int]) -> bool:
        m = CLAUSE.match(line)
        if m is None or self.current is None:
            return False
        num, suffix = int(m.group(1)), m.group(2)
        if not _accept_clause(num, suffix, self.clause, self.expected_clause):
            return False
        self.clause = Clause(clause_no=f"{num}{suffix}", text=m.group(3), footnote_refs=markers)
        self.current.clauses.append(self.clause)
        if suffix == "":
            self.expected_clause = num + 1
        self.point = None
        self.expected_point = 0
        return True

    def _start_point(self, line: str, markers: list[int]) -> bool:
        m = POINT.match(line)
        if m is None or self.clause is None:
            return False
        letter = m.group(1)
        if self.expected_point >= len(POINT_ORDER) or letter != POINT_ORDER[self.expected_point]:
            return False
        self.point = Point(letter=letter, text=m.group(2))
        self.clause.points.append(self.point)
        self.expected_point += 1
        self.clause.footnote_refs.extend(markers)
        return True

    def _append_text(self, line: str, markers: list[int]) -> None:
        """Continuation of the current point, clause or article body."""
        if self.current is None:
            return
        if self.point is not None:
            self.point.text += " " + line
        elif self.clause is not None:
            self.clause.text += " " + line
        else:
            self.current.text += " " + line
        if self.clause is not None:
            self.clause.footnote_refs.extend(markers)
        else:
            self.current.footnote_refs.extend(markers)


def parse(
    body_lines: Sequence[str], footnotes: Mapping[int, str]
) -> tuple[list[Article], list[Amendment], list[int]]:
    """Return (articles, amendments, unattached_footnote_numbers)."""
    state = _LawParser()
    for raw in body_lines:
        state.feed(raw)
    _normalise(state.articles)
    _attach_amendments(state, footnotes)
    attached = {n for a in state.articles for n in a.footnote_refs}
    attached |= {n for a in state.articles for c in a.clauses for n in c.footnote_refs}
    unattached = sorted(set(footnotes) - attached)
    unattached += [n for n in state.pending_markers if n not in unattached]
    return state.articles, list(state.amendments_by_no.values()), sorted(set(unattached))


def _normalise(articles: list[Article]) -> None:
    for art in articles:
        art.article_title = art.article_title.strip()
        art.text = " ".join(art.text.split())
        for c in art.clauses:
            c.text = " ".join(c.text.split())
            for p in c.points:
                p.text = " ".join(p.text.split())
        art.refs = find_refs(_article_full_text(art))


def _attach_amendments(state: _LawParser, footnotes: Mapping[int, str]) -> None:
    store = state.amendments_by_no
    for art in state.articles:
        for c in art.clauses:
            for number in c.footnote_refs:
                if (amend := build_amendment(store, footnotes, number)) is not None:
                    c.amendments.append(amend)
        for number in art.footnote_refs:
            if (amend := build_amendment(store, footnotes, number)) is not None:
                amend.scope = "chapter" if number in state.heading_nos else "article"
                art.amendments.append(amend)
    # Footnotes outside any article (the preamble) still get a record.
    for number in footnotes:
        build_amendment(store, footnotes, number)


def _article_full_text(art: Article) -> str:
    parts = [art.article_title, art.text]
    for c in art.clauses:
        parts.append(c.text)
        parts.extend(p.text for p in c.points)
    return " ".join(parts)
