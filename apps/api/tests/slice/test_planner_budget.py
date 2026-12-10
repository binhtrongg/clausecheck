"""Fetched references must neither fill the planner's budget nor cost it the calculation.

The law's real articles, a scripted model and no service call.
"""

import itertools
from collections.abc import Sequence
from dataclasses import replace

import pytest
from eval.runners.planner_context import Scenario, lengths, measure, scenarios

from adapters.fakes.event_sink import RecordingEventSink
from agent.planner_budget import SHORT_PREVIEW_CHARS, PlannerBudget, ToolRead
from agent.tools import GetArticleTool
from app.config import Settings
from ports.llm_client import ChatMessage
from retrieval.catalog import ChunkCatalog
from retrieval.search import RetrievedArticle
from tests.slice.test_xref_agent import container_for, read, run_search, tool_texts

SIZES = lengths()
LONGEST = sorted(SIZES, key=lambda no: -SIZES[no])
PREVIEW = 1500


def real_articles(numbers: Sequence[int]) -> tuple[RetrievedArticle, ...]:
    settings = Settings(profile="shipping_v2")
    catalog = ChunkCatalog.load(settings.chunks_file)
    tool = GetArticleTool(catalog, {}, law_id=settings.law_id, max_refs=3)
    return tuple(a for no in numbers if (a := tool.article(no)))


def planner_view(reads: Sequence[ToolRead]) -> list[ChatMessage]:
    return [ChatMessage("tool", r.text(), tool_call_id=r.call_id) for r in reads]


def two_reads() -> tuple[ToolRead, ToolRead]:
    searched = real_articles(LONGEST[:5]), real_articles(LONGEST[5:10])
    fetched = real_articles(LONGEST[10:12]), real_articles(LONGEST[12:14])
    return (
        ToolRead("a", searched[0], fetched[0], PREVIEW),
        ToolRead("b", searched[1], fetched[1], PREVIEW),
    )


def test_nothing_is_cut_while_there_is_room() -> None:
    reads = two_reads()
    messages = planner_view(reads)
    kept = PlannerBudget(100_000, 2.3).fit(messages, (), reads, 0, {})
    assert kept == (messages, reads)


def test_the_least_cited_fetched_article_goes_first_and_alone_if_that_is_enough() -> None:
    reads = two_reads()
    messages = planner_view(reads)
    # Just under what the next call would take, so that hiding one article is enough.
    size = PlannerBudget(1, 2.3).estimate(messages, ())
    budget = PlannerBudget(int((size - 100) / 0.8), 2.3)
    citations = {LONGEST[10]: 2, LONGEST[11]: 1, LONGEST[12]: 3, LONGEST[13]: 2}
    fitted, kept = budget.fit(messages, (), reads, 0, citations)
    assert [r.hidden for r in kept] == [frozenset({LONGEST[11]}), frozenset()]
    assert f"Điều {LONGEST[11]}. " in fitted[0].content
    assert "(đã lấy thêm theo dẫn chiếu)" in fitted[0].content
    assert [r.preview_chars for r in kept] == [PREVIEW, PREVIEW]


def test_searched_articles_are_shortened_only_after_every_fetched_one_is_hidden() -> None:
    reads = two_reads()
    fitted, kept = PlannerBudget(100, 2.3).fit(planner_view(reads), (), reads, 0, {})
    assert all(r.hidden == {a.article_no for a in r.fetched} for r in kept)
    assert [r.preview_chars for r in kept] == [SHORT_PREVIEW_CHARS] * 2
    assert [m.content for m in fitted] == [r.text() for r in kept]


def test_a_read_that_is_not_cut_is_worded_as_before() -> None:
    first, _ = two_reads()
    plain = replace(first, searched=(*first.searched, *first.fetched), fetched=())
    assert first.text() == plain.text()


@pytest.mark.parametrize(
    ("question_chars", "with_history", "output_tokens", "groups"),
    list(itertools.product((200, 4000), (False, True), (200, 1000), (2, 3, 4))),
)
async def test_fetched_articles_never_cost_the_calculation_or_a_search(
    question_chars: int, with_history: bool, output_tokens: int, groups: int
) -> None:
    worst = scenarios(SIZES)[0]
    scenario = replace(
        worst,
        results=worst.results[:groups],
        question_chars=question_chars,
        with_history=with_history,
        output_tokens=output_tokens,
    )
    without = await measure(replace(scenario, fetched_per_call=0), safety_net=True)
    with_refs = await measure(scenario, safety_net=True)
    assert with_refs.searches >= without.searches
    assert with_refs.calculated >= without.calculated


# Budgets where the fetched articles' own tokens decide whether the calculation is reached.
@pytest.mark.parametrize(("groups", "max_tokens"), [(2, 16_000), (3, 22_000), (4, 34_000)])
async def test_the_fetched_articles_tokens_are_not_what_ends_the_loop(
    groups: int, max_tokens: int
) -> None:
    worst = scenarios(SIZES)[0]
    scenario = replace(
        worst,
        results=worst.results[:groups],
        question_chars=200,
        with_history=False,
        output_tokens=200,
    )
    run = await measure(scenario, safety_net=True, max_tokens=max_tokens)
    # The real total is over the budget by then, and the calculation still ran.
    assert run.cumulative[-2] >= max_tokens
    assert (run.searches, run.calculated) == (groups, True)


async def test_two_searches_over_the_longest_articles_still_reach_the_calculation() -> None:
    scenario: Scenario = replace(
        scenarios(SIZES)[0],
        results=scenarios(SIZES)[0].results[:2],
        question_chars=200,
        with_history=False,
        output_tokens=400,
    )
    run = await measure(scenario, safety_net=True)
    assert (run.searches, run.calculated) == (2, True)


async def test_four_sequential_searches_at_worst_lose_the_calculation_either_way() -> None:
    """A known limit, not caused by the references: the budget is spent without them too."""
    with_refs, without = scenarios(SIZES)[:2]
    for scenario in (with_refs, without):
        run = await measure(scenario, safety_net=True)
        assert (run.searches, run.calculated) == (4, False)


async def test_the_answer_still_gets_what_the_planner_was_not_shown() -> None:
    container, llm = await container_for("shipping_v2", agent_max_planner_tokens=3000)
    llm.queue((read(1, 42),), "xong")
    outcome = await run_search(container, RecordingEventSink())
    seen = tool_texts(llm.requests[1])[0]
    assert "(đã lấy thêm theo dẫn chiếu)" in seen
    fetched = {a.article_no: a for a in outcome.articles}[47]
    assert sum(len(c.text) for c in fetched.chunks) > 500
