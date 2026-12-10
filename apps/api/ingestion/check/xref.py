"""Check the cross-reference table against the law's text: `uv run python -m ingestion.check.xref`.

Offline: it reads articles.jsonl only. No embedding, no model call.
"""

import argparse
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel

from ingestion.parse.refs import find_refs
from ingestion.paths import PARSED_DIR
from retrieval.xref import reference_graph

ARTICLES_FILE = PARSED_DIR / "articles.jsonl"
# An article that cites this many others is worth a look: it can fill every expansion slot.
MANY_REFS = 5
WATCHED_ARTICLE = 47


class _Point(BaseModel):
    text: str


class _Clause(BaseModel):
    text: str
    points: list[_Point] = []


class LawArticle(BaseModel):
    article_no: int
    article_title: str
    text: str
    clauses: list[_Clause] = []
    refs: list[int]

    def full_text(self) -> str:
        """The same pieces, in the same order, as the parser reads references from."""
        parts = [self.article_title, self.text]
        for clause in self.clauses:
            parts.append(clause.text)
            parts.extend(point.text for point in clause.points)
        return " ".join(parts)


@dataclass(frozen=True)
class XrefReport:
    articles: int
    with_references: int
    references: int
    # (article, number) pairs
    missing_targets: tuple[tuple[int, int], ...]
    self_references: tuple[int, ...]
    mutual: tuple[tuple[int, int], ...]
    # Groups of three or more articles that reach each other.
    cycles: tuple[tuple[int, ...], ...]
    many: tuple[tuple[int, int], ...]
    # Articles whose stored list differs from what the text gives today.
    stale: tuple[int, ...]
    citing_watched: tuple[int, ...]


def load_articles(path: Path) -> list[LawArticle]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [LawArticle.model_validate_json(line) for line in lines if line.strip()]


def _reachable(graph: dict[int, tuple[int, ...]], start: int) -> set[int]:
    seen: set[int] = set()
    todo = list(graph[start])
    while todo:
        number = todo.pop()
        if number not in seen:
            seen.add(number)
            todo.extend(graph[number])
    return seen


def _cycles(graph: dict[int, tuple[int, ...]]) -> list[tuple[int, ...]]:
    reach = {number: _reachable(graph, number) for number in graph}
    groups = {
        tuple(sorted({number, *(other for other in reach[number] if number in reach[other])}))
        for number in graph
    }
    return sorted(group for group in groups if len(group) > 2)


def _mutual(graph: dict[int, tuple[int, ...]]) -> list[tuple[int, int]]:
    return [(a, n) for a, cited in graph.items() for n in cited if a < n and a in graph[n]]


def build_report(articles: list[LawArticle], watched: int = WATCHED_ARTICLE) -> XrefReport:
    refs = {a.article_no: a.refs for a in articles}
    graph = reference_graph(refs)
    return XrefReport(
        articles=len(articles),
        with_references=sum(1 for cited in graph.values() if cited),
        references=sum(len(cited) for cited in graph.values()),
        missing_targets=tuple((a, n) for a, cited in refs.items() for n in cited if n not in refs),
        self_references=tuple(a for a, cited in refs.items() if a in cited),
        mutual=tuple(_mutual(graph)),
        cycles=tuple(_cycles(graph)),
        many=tuple((a, len(cited)) for a, cited in graph.items() if len(cited) >= MANY_REFS),
        stale=tuple(a.article_no for a in articles if find_refs(a.full_text()) != a.refs),
        citing_watched=tuple(a for a, cited in graph.items() if watched in cited),
    )


def render(report: XrefReport, watched: int = WATCHED_ARTICLE) -> str:
    return "\n".join(
        (
            f"articles: {report.articles}",
            f"articles with references: {report.with_references}",
            f"references in all: {report.references}",
            f"references to articles that do not exist: {list(report.missing_targets)}",
            f"self-references: {list(report.self_references)}",
            f"pairs that cite each other: {list(report.mutual)}",
            f"cycles of three or more: {list(report.cycles)}",
            f"articles with {MANY_REFS} references or more: {list(report.many)}",
            f"stored lists that differ from the text: {list(report.stale)}",
            f"articles citing Điều {watched}: {list(report.citing_watched)}",
        )
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--articles", type=Path, default=ARTICLES_FILE)
    arguments = parser.parse_args()
    print(render(build_report(load_articles(arguments.articles))))


if __name__ == "__main__":
    main()
