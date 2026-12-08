"""Data model for a parsed law: articles, clauses, points and amendment records."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Amendment:
    """One footnote that records an amendment. Effective dates may be conditional or several,
    so they are a list (empty means none was stated), not a single date."""

    footnote_no: int
    raw_text: str
    amending_law: str | None
    effective_dates: list[str] = field(default_factory=list)
    # "clause": marker on a numbered clause; "article": on the article heading;
    # "chapter": on a chapter or section heading, so it applies to the whole chapter.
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
