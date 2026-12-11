"""The synthetic lookup set: deterministic, labelled with what exists, and measurable offline."""

import re
from pathlib import Path

from eval.lookup.articles import is_substantive, load_articles
from eval.lookup.generate import (
    QUESTIONS_FILE,
    build_questions,
    load_paraphrases,
    load_questions,
)
from eval.lookup.paraphrase import problems
from eval.lookup.report import render
from eval.lookup.run import VARIANTS, clause_found, measure_lookup

from adapters.cached_reranker import CachedReranker
from adapters.no_rerank import NoRerank
from app.composition import build_container
from app.config import Settings
from retrieval.catalog import LawChunk
from retrieval.search import RetrievedArticle


def test_the_same_seed_gives_the_committed_file() -> None:
    built = build_questions(load_articles(), load_paraphrases())
    assert "".join(q.model_dump_json() + "\n" for q in built) == QUESTIONS_FILE.read_text(
        encoding="utf-8"
    )
    assert build_questions(load_articles(), load_paraphrases(), seed=1) != built


def test_every_label_points_at_an_article_and_clause_that_exist() -> None:
    articles = {a.article_no: a for a in load_articles()}
    rows = load_questions()
    assert len({row.id for row in rows}) == len(rows)
    for row in rows:
        clauses = {c.clause_no for c in articles[row.article].clauses}
        assert row.clause is None or row.clause in clauses, row.id


def test_paraphrases_name_no_article_or_clause_number() -> None:
    rewritten = [row for row in load_questions() if row.type == "c"]
    assert rewritten
    assert not [r.id for r in rewritten if re.search(r"(?i)(điều|khoản)\s*\d", r.question)]


def test_a_paraphrase_with_a_number_or_a_copied_title_is_reported() -> None:
    assert problems("Khoản 2 nói gì?", "Tiền lương")
    assert problems("Cho hỏi về trợ cấp thôi việc", "Trợ cấp thôi việc")
    assert problems("Tôi nghỉ thì được bao nhiêu tiền?", "Trợ cấp thôi việc") == []


def test_only_a_bare_delegation_is_left_out() -> None:
    left_out = [a.article_no for a in load_articles() if not is_substantive(a)]
    assert left_out == [157]


def test_a_clause_is_found_in_its_own_chunk_or_in_an_unsplit_article() -> None:
    row = next(r for r in load_questions() if r.clause)

    def article(clause_no: str | None) -> list[RetrievedArticle]:
        chunk = LawChunk(
            chunk_id="x",
            law_id="law",
            article_no=row.article,
            clause_no=clause_no,
            article_title="t",
            text="x",
        )
        return [RetrievedArticle(row.article, 1.0, (chunk,))]

    assert clause_found(row, article(row.clause), 1)
    assert clause_found(row, article(None), 1)
    assert not clause_found(row, article("99"), 1)


async def test_the_lookup_measurement_runs_offline(tmp_path: Path) -> None:
    settings = Settings(reranker_provider="none")
    container = build_container(settings, persist_ledger=False)
    named = settings.model_copy(update={"reranker_provider": "cloudflare"})
    rows = [row for row in load_questions() if row.article == 35]
    report = await measure_lookup(container, named, rows, container.embedder)
    assert [c.variant for c in report.flags.configs] == list(VARIANTS)
    assert {hit.variant for hit in report.clauses} == {v.name for v in VARIANTS}
    assert "diễn đạt lại" in render(report)


async def test_a_scored_pair_is_not_sent_again(tmp_path: Path) -> None:
    file = tmp_path / "scores.jsonl"
    first = CachedReranker(NoRerank(), file)
    scored = await first.rerank("q", ["a", "b"], 2)
    again = CachedReranker(NoRerank(), file)
    assert await again.rerank("q", ["a", "b"], 2) == scored
    assert (len(first.seconds), again.seconds) == (1, [])
