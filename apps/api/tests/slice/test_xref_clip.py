"""A long fetched article is cut to whole clauses: the ones referred to, else the first ones."""

import pytest

from agent.tools import GetArticleTool
from agent.xref import PARTIAL_NOTE, CrossReferences
from app.config import Settings
from retrieval.catalog import ChunkCatalog, LawChunk
from retrieval.search import RetrievedArticle
from retrieval.xref import named_clauses


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("theo khoản 5 Điều 42 của Bộ luật này", {"5"}),
        ("quy định tại các khoản 1, 2 và 3 Điều 42", {"1", "2", "3"}),
        ("khoản 1 và khoản 2 Điều 42", {"1", "2"}),
        ("điểm a khoản 1a của Điều 42", {"1a"}),
        ("theo quy định tại Điều 42", set()),
        ("khoản 2 Điều 420", set()),
        ("khoản 2 Điều này và Điều 42", set()),
    ],
)
def test_the_clauses_a_reference_names_are_read(text: str, expected: set[str]) -> None:
    assert named_clauses(text, 42) == expected


def clause(article_no: int, number: str, text: str) -> LawChunk:
    return LawChunk(
        chunk_id=f"l:{article_no}:{number}",
        law_id="l",
        article_no=article_no,
        clause_no=number,
        article_title="T",
        text=text,
    )


def expand_one(source_text: str, max_chars: int) -> RetrievedArticle:
    long = [clause(2, str(n), f"{n}" * 100) for n in range(1, 6)]
    catalog = ChunkCatalog([clause(1, "1", source_text), *long])
    tool = GetArticleTool(catalog, {}, law_id="l", max_refs=3)
    xref = CrossReferences({1: (2,), 2: ()}, tool.article, max_per_call=3, max_chars=max_chars)
    (article,) = xref.expand([1], {1})
    return article


def test_the_clause_referred_to_is_kept() -> None:
    article = expand_one("theo khoản 4 Điều 2", 250)
    assert [c.clause_no for c in article.chunks] == ["4"]
    assert article.chunks[0].text == f"{'4' * 100}\n{PARTIAL_NOTE.format(article=2)}"


def test_without_a_named_clause_the_first_ones_are_kept() -> None:
    article = expand_one("theo Điều 2", 250)
    assert [c.clause_no for c in article.chunks] == ["1", "2"]


def test_one_clause_is_kept_whole_even_when_it_alone_is_too_long() -> None:
    article = expand_one("theo khoản 3 Điều 2", 10)
    assert article.chunks[0].text.startswith("3" * 100 + "\n")


def test_a_short_article_is_untouched() -> None:
    article = expand_one("theo khoản 4 Điều 2", 3000)
    assert [c.clause_no for c in article.chunks] == ["1", "2", "3", "4", "5"]
    assert "Chỉ trích" not in article.chunks[-1].text


def test_every_long_article_of_the_law_is_cut_to_about_the_limit() -> None:
    settings = Settings(profile="shipping_v2")
    catalog = ChunkCatalog.load(settings.chunks_file)
    tool = GetArticleTool(catalog, {}, law_id=settings.law_id, max_refs=3)
    numbers = {c.article_no for c in catalog.chunks}
    graph = {0: tuple(numbers)}
    xref = CrossReferences(
        graph, tool.article, max_per_call=len(numbers), max_chars=settings.xref_max_chars
    )
    longest_clause = max(len(c.text) for c in catalog.chunks)
    for article in xref.expand([0], set()):
        size = sum(len(c.text) for c in article.chunks)
        assert size <= max(settings.xref_max_chars, longest_clause) + len(PARTIAL_NOTE) + 5
