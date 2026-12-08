import json
from pathlib import Path

import pytest
from eval.runners.oracle import OracleRetriever, oracle_articles
from eval.runners.oracle_score import Run, Scored, per_question, summary, verdict_on

from retrieval.catalog import ChunkCatalog, LawChunk


def _chunk(article: int, part: int) -> LawChunk:
    return LawChunk(
        chunk_id=f"{article}-{part}",
        law_id="law",
        article_no=article,
        clause_no=str(part),
        article_title="t",
        text=f"{article}.{part}",
    )


def test_oracle_articles_join_expected_and_evidence_in_article_order(tmp_path: Path) -> None:
    rows = [
        {"id": "a", "expected_articles": [{"article": 9}], "evidence": [{"article": 2}]},
        {"id": "other", "expected_articles": [{"article": 1}]},
    ]
    path = tmp_path / "labels.jsonl"
    path.write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")
    assert oracle_articles(path, {"a"}) == {"a": [2, 9]}


async def test_oracle_returns_every_chunk_of_each_article_whatever_top_k() -> None:
    catalog = ChunkCatalog([_chunk(1, 1), _chunk(2, 1), _chunk(2, 2), _chunk(3, 1)])
    found = await OracleRetriever(catalog, {"q": [2, 3]}, "law").search("q", 1)
    assert [c.text for a in found for c in a.chunks] == ["2.1", "2.2", "3.1"]


async def test_oracle_refuses_an_article_that_is_not_in_the_corpus() -> None:
    with pytest.raises(ValueError, match="not in the corpus"):
        await OracleRetriever(ChunkCatalog([]), {"q": [7]}, "law").search("q", 5)


def test_questions_are_compared_on_the_mean_of_both_runs() -> None:
    def run(soft: float) -> Run:
        return Run("oracle", {"q": Scored(soft, True, False, 0, True)})

    assert per_question([run(0.5), run(1.0)], "oracle") == {"q": 0.75}
    assert [verdict_on(0.5, v) for v in (0.75, 0.5, 0.0)] == ["better", "same", "worse"]


def test_summary_says_so_when_a_run_has_no_judgement_for_the_questions() -> None:
    assert summary([Run("oracle", {})], {"q": "A"}, ["q"]) == ["oracle run 1: no judged answer"]
