"""Answer pipeline: citations are mandatory and events follow the protocol."""

import pytest

from adapters.fakes.event_sink import RecordingEventSink
from adapters.system_clock import SystemClock
from agent.answer import Answer
from agent.citations import Citation, find_citations
from agent.draft import UNCITED_FALLBACK
from events.emitter import RunEmitter
from events.schema import BlockStart, BlockStop, CitationBlock
from ports.errors import PortError
from tests.slice.support import build_pipeline


async def _run(replies: list[str]) -> tuple[Answer, RecordingEventSink]:
    sink = RecordingEventSink()
    pipeline = await build_pipeline(replies)
    answer = await pipeline.run("hỏi", RunEmitter(sink, SystemClock(), "r1"))
    return answer, sink


def test_citations_are_parsed_once_each() -> None:
    text = "A [Điều 25]. B [Điều 36, khoản 2] và [Điều 36, khoản 2, điểm a]. Điều 9."
    assert find_citations(text) == [Citation(25, None), Citation(36, "2")]


async def test_cited_answer_emits_ordered_events_with_closed_blocks() -> None:
    answer, sink = await _run(["Đúng [Điều 1, khoản 2]."])
    assert answer.citations == (Citation(1, "2"),)
    assert [e.seq for e in sink.events] == list(range(1, len(sink.events) + 1))
    assert sink.events[0].type == "run_start"
    assert sink.events[-1].type == "run_stop"
    started = [e.id for e in sink.events if isinstance(e, BlockStart)]
    assert started == [e.id for e in sink.events if isinstance(e, BlockStop)]
    cited = [
        e.block
        for e in sink.events
        if isinstance(e, BlockStart) and isinstance(e.block, CitationBlock)
    ]
    assert [(c.article_no, c.clause_no) for c in cited] == [(1, "2")]


async def test_uncited_answer_is_retried_once() -> None:
    answer, _ = await _run(["Không dẫn gì.", "Đúng [Điều 2]."])
    assert answer.llm_calls == 2
    assert answer.text == "Đúng [Điều 2]."


async def test_citing_an_article_outside_the_context_is_rejected() -> None:
    answer, _ = await _run(["Theo [Điều 99].", "Theo [Điều 99]."])
    assert answer.text == UNCITED_FALLBACK
    assert answer.rejected_text == "Theo [Điều 99]."
    assert answer.ungrounded == (99,)
    assert answer.citations == ()


async def test_refusal_needs_no_citation() -> None:
    answer, _ = await _run(["Không đủ căn cứ: ngoài phạm vi."])
    assert answer.llm_calls == 1
    assert answer.rejected_text is None


async def test_failure_leaves_no_open_block() -> None:
    sink = RecordingEventSink()
    pipeline = await build_pipeline([])
    with pytest.raises(PortError):
        await pipeline.run("hỏi", RunEmitter(sink, SystemClock(), "r1"))
    opened = sum(isinstance(e, BlockStart) for e in sink.events)
    assert opened == sum(isinstance(e, BlockStop) for e in sink.events)
