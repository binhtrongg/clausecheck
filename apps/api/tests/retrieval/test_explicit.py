import pytest

from retrieval.catalog import ChunkCatalog, LawChunk
from retrieval.explicit import ExplicitArticleRetriever, Mention, named_articles
from retrieval.search import RetrievedArticle


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("Điều 35 quy định gì?", [(35, None)]),
        ("Theo khoản 2 Điều 35, tôi báo trước bao lâu?", [(35, "2")]),
        ("điều 35 khoản 3 nói gì", [(35, "3")]),
        ("Điều 35 Bộ luật Lao động", [(35, None)]),
        ("điều 35 của BLLĐ 2019", [(35, None)]),
        ("Trong hợp đồng lao động, theo Điều 35 Luật Lao động thì sao?", [(35, None)]),
        ("Công ty chấm dứt hợp đồng theo quy định tại Điều 36 có đúng?", [(36, None)]),
        ("So sánh Điều 35 và Điều 36.", [(35, None), (36, None)]),
        ("Khoản 1 Điều 35, khoản 2 Điều 36", [(35, "1"), (36, "2")]),
    ],
)
def test_an_article_of_the_labour_code_is_found(
    query: str, expected: list[tuple[int, str | None]]
) -> None:
    assert named_articles(query) == [Mention(number, clause) for number, clause in expected]


@pytest.mark.parametrize(
    "query",
    [
        "Điều 5 của hợp đồng ghi tôi phải đền 3 tháng lương",
        "điều 5 trong HĐLĐ có hợp lệ không",
        "Khoản 2 Điều 5 hợp đồng",
        "Trong hợp đồng của em, điều 5 ghi không được nghỉ",
        "Hợp đồng của tôi có điều 7 về bảo mật",
        "Điều 5 nội quy công ty",
        "Điều 5 Nghị định 145",
        "Điều 5 Luật Bảo hiểm xã hội",
        "Điều 5 Bộ luật Dân sự",
        "Điều 38 Bộ luật Lao động 2012",
        "điều kiện 3 tháng thử việc",
        "mục 3.5",
    ],
)
def test_a_number_of_another_document_is_left_alone(query: str) -> None:
    assert named_articles(query) == []


def _chunk(article_no: int, clause_no: str | None) -> LawChunk:
    return LawChunk(
        chunk_id=f"law:{article_no}:{clause_no}",
        law_id="law",
        article_no=article_no,
        clause_no=clause_no,
        article_title="t",
        text="x",
    )


class _Fixed:
    law_id = "law"

    def __init__(self, *numbers: int) -> None:
        self._found = [RetrievedArticle(n, 0.5, (_chunk(n, "1"),)) for n in numbers]

    async def search(self, question: str, top_k: int) -> list[RetrievedArticle]:
        return self._found[:top_k]


CATALOG = ChunkCatalog([_chunk(n, c) for n in (1, 2, 3, 9) for c in ("1", "2")])


async def _search(query: str) -> list[RetrievedArticle]:
    return await ExplicitArticleRetriever(_Fixed(1, 2, 3), CATALOG).search(query, 3)


async def test_a_missing_named_article_is_added_first_and_nothing_is_replaced() -> None:
    found = await _search("Điều 9")
    assert [a.article_no for a in found] == [9, 1, 2, 3]
    assert [c.clause_no for c in found[0].chunks] == ["1", "2"]


async def test_a_retrieved_named_article_moves_to_the_head_with_the_named_clause() -> None:
    found = await _search("khoản 2 Điều 3")
    assert [a.article_no for a in found] == [3, 1, 2]
    assert [c.clause_no for c in found[0].chunks] == ["2", "1"]


@pytest.mark.parametrize("query", ["Điều 999", "nghỉ phép"])
async def test_without_a_known_article_the_results_are_unchanged(query: str) -> None:
    assert await _search(query) == await _Fixed(1, 2, 3).search(query, 3)
