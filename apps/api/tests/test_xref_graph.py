"""The cross-reference table: what is kept, what is fetched, and that it matches the law."""

import subprocess
import sys
from pathlib import Path

from ingestion.check.xref import ARTICLES_FILE, LawArticle, build_report, load_articles, render
from retrieval.catalog import load_refs
from retrieval.xref import reference_graph, referenced

API_ROOT = Path(__file__).resolve().parents[1]


def article(number: int, refs: list[int], text: str = "") -> LawArticle:
    return LawArticle(article_no=number, article_title="", text=text, refs=refs)


def test_the_table_drops_self_references_and_unknown_articles() -> None:
    assert reference_graph({1: [1, 2, 999, 2], 2: []}) == {1: (2,), 2: ()}


def test_references_already_held_are_left_out_and_the_limit_holds() -> None:
    graph = {1: (2, 3, 4, 5, 6)}
    assert referenced(graph, [1], {1, 3}, limit=3) == [2, 4, 5]


def test_an_article_cited_by_more_sources_comes_first() -> None:
    graph = {34: (35, 36, 42), 42: (44, 47), 43: (44, 47)}
    assert referenced(graph, [34, 42, 43], {34, 42, 43}, limit=3) == [44, 47, 35]


def test_the_report_finds_each_kind_of_oddity() -> None:
    found = build_report(
        [
            article(1, [1, 2, 9], "Điều 1, Điều 2 và Điều 9"),
            article(2, [3], "Điều 3"),
            article(3, [1], "Điều 1"),
            article(4, [5], "Điều 5"),
            article(5, [4], "Điều 4"),
            article(6, [1, 2, 3, 4, 5], "các điều 1, 2, 3, 4 và 5"),
            article(7, [], "Điều 1"),
        ],
        watched=1,
    )
    assert found.missing_targets == ((1, 9),)
    assert found.self_references == (1,)
    assert found.mutual == ((4, 5),)
    assert found.cycles == ((1, 2, 3),)
    assert found.many == ((6, 5),)
    assert found.stale == (7,)
    assert found.citing_watched == (3, 6)


def test_the_stored_table_matches_the_law() -> None:
    report = build_report(load_articles(ARTICLES_FILE))
    assert (report.articles, report.with_references, report.references) == (220, 65, 120)
    assert not (report.stale or report.missing_targets or report.self_references)
    assert report.citing_watched == (42, 43)
    assert reference_graph(load_refs(ARTICLES_FILE))[42] == (44, 47)
    assert "articles citing Điều 47: [42, 43]" in render(report)


def test_the_check_loads_no_adapter_so_it_cannot_embed() -> None:
    code = (
        "import sys, ingestion.check.xref as xref; xref.main(); "
        "sys.exit(any(name.split('.')[0] in ('adapters', 'app', 'httpx') for name in sys.modules))"
    )
    done = subprocess.run(
        [sys.executable, "-c", code], cwd=API_ROOT, capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, done.stderr
    assert "articles citing Điều 47: [42, 43]" in done.stdout
