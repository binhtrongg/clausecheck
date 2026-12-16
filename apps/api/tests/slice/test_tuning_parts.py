"""What the flags are built from: the record of text sent, and searches run together."""

import asyncio
import sys
from dataclasses import replace

import pytest

from agent.act_round import ActRound, ActSettings
from agent.resent import Shown, count_repeats, reference_line
from agent.tool_read import ToolRead, render_reads
from agent.tools import ToolContext, ToolRequest, ToolResult
from ports.errors import PortError
from ports.llm_client import ToolCall, ToolSpec
from retrieval.catalog import ChunkAmendment, LawChunk
from retrieval.search import RetrievedArticle
from tests.slice.support import chunk

FIRST, SECOND = chunk(1, "1", "khoản một " * 20), chunk(1, "2", "khoản hai " * 20)


def article(*chunks: LawChunk, number: int = 1) -> RetrievedArticle:
    return RetrievedArticle(number, 1.0, chunks)


def read(call_id: str, *articles: RetrievedArticle, preview: int = 1500) -> ToolRead:
    return ToolRead(call_id, articles, (), preview)


def test_an_article_sent_before_becomes_a_reference_line() -> None:
    whole = article(FIRST, SECOND)
    first, second = render_reads([read("a", whole), read("b", whole)], dedupe=True)
    assert second == reference_line(whole)
    assert FIRST.text in first and SECOND.text in first


def test_without_dedupe_every_result_is_sent_as_before() -> None:
    reads = [read("a", article(FIRST)), read("b", article(FIRST))]
    assert render_reads(reads, dedupe=False) == [r.text() for r in reads]


def test_a_clause_not_sent_yet_is_sent_in_full() -> None:
    _, second = render_reads(
        [read("a", article(FIRST)), read("b", article(FIRST, SECOND))], dedupe=True
    )
    assert SECOND.text in second


def test_clauses_already_sent_are_not_sent_again_in_another_order() -> None:
    _, second = render_reads(
        [read("a", article(FIRST, SECOND)), read("b", article(SECOND, FIRST))], dedupe=True
    )
    assert SECOND.text not in second


def test_a_whole_read_after_a_cut_preview_is_sent_in_full() -> None:
    whole = article(FIRST, SECOND)
    reads = [read("a", whole, preview=100), replace(read("b", whole), preview_chars=sys.maxsize)]
    assert SECOND.text in render_reads(reads, dedupe=True)[1]


def test_shortening_the_first_copy_brings_the_later_one_back() -> None:
    whole = article(FIRST, SECOND)
    reads = [read("a", whole), read("b", whole)]
    shortened = [replace(reads[0], preview_chars=50), reads[1]]
    assert SECOND.text in render_reads(shortened, dedupe=True)[1]


def test_an_amendment_line_not_sent_yet_keeps_the_article() -> None:
    note = ChunkAmendment(amending_law="Luật 1", effective_dates=("2027-01-01",), scope="clause")
    amended = FIRST.model_copy(update={"amended_by": (note,)})
    _, second = render_reads([read("a", article(FIRST)), read("b", article(amended))], dedupe=True)
    assert "Amended by Luật 1" in second


def test_repeats_are_split_by_the_round_that_showed_them_first() -> None:
    one, two = article(FIRST), article(SECOND, number=2)
    shown = [[Shown(one, 1500), Shown(one, 1500)], [Shown(one, 1500), Shown(two, 1500)]]
    found = count_repeats(shown)
    assert (found.same_round_articles, found.earlier_rounds_articles) == (1, 1)
    assert found.same_round_chars == found.earlier_rounds_chars > 0


class _Meet:
    """A search that finishes only once `parties` of them are running."""

    spec = ToolSpec("search_law", "", {})

    def __init__(self, parties: int, *, fail: str | None = None) -> None:
        self.barrier = asyncio.Barrier(parties)
        self.fail = fail
        self.cancelled: list[str] = []

    def parse(self, arguments: str) -> ToolRequest | None:
        return ToolRequest("search_law", arguments, arguments)

    async def run(self, request: ToolRequest, ctx: ToolContext) -> ToolResult:
        if request.argument == self.fail:
            raise PortError("no")
        try:
            await self.barrier.wait()
        except asyncio.CancelledError:
            self.cancelled.append(request.argument)
            raise
        return ToolResult(())


def _round(tool: _Meet, *, parallel: bool) -> ActRound:
    settings = ActSettings({"search_law": tool}, 4, 2, 3, 1500, None, None, parallel=parallel)
    return ActRound(settings, [], 0, 0, 0, (), (), (), (), (), ToolContext())


CALLS = (ToolCall("1", "search_law", "a"), ToolCall("2", "search_law", "b"))


@pytest.fixture(autouse=True)
def quiet_steps(monkeypatch: pytest.MonkeyPatch) -> None:
    """Outside the graph there is no stream to report steps to."""
    monkeypatch.setattr("agent.act_round.get_stream_writer", lambda: lambda _: None)


async def test_parallel_searches_of_one_round_run_at_the_same_time() -> None:
    done = _round(_Meet(2), parallel=True)
    async with asyncio.timeout(1):
        await done.run(CALLS)
    assert [m.tool_call_id for m in done.messages] == ["1", "2"]


async def test_searches_run_one_after_another_without_the_flag() -> None:
    with pytest.raises(TimeoutError):
        async with asyncio.timeout(0.1):
            await _round(_Meet(2), parallel=False).run(CALLS)


async def test_a_failed_search_cancels_the_others_of_its_round() -> None:
    tool = _Meet(2, fail="a")
    with pytest.raises(PortError):
        await _round(tool, parallel=True).run(CALLS)
    assert tool.cancelled == ["b"]
