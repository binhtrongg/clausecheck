"""Query rewriting: cached, free of invented article numbers, and only used for retrieval."""

from pathlib import Path

from adapters.fakes.event_sink import RecordingEventSink
from adapters.fakes.llm import ScriptedLLM
from adapters.system_clock import SystemClock
from agent.answer import AnswerPipeline
from agent.rewrite import QueryRewriter
from events.emitter import RunEmitter
from events.schema import BlockStart, StepBlock
from tests.slice.support import build_pipeline


async def test_rewrite_is_cached_on_disk(tmp_path: Path) -> None:
    first = QueryRewriter(ScriptedLLM(["làm thêm giờ"]), "rewrite", tmp_path)
    assert (await first.rewrite("tăng ca")).rewritten == "làm thêm giờ"
    # A second process has no reply left to give, so it must read the cache.
    second = QueryRewriter(ScriptedLLM([]), "combined", tmp_path)
    cached = await second.rewrite("tăng ca")
    assert second.search_query(cached) == "tăng ca\nlàm thêm giờ"


async def test_invented_article_numbers_are_removed_but_the_users_own_stay() -> None:
    rewriter = QueryRewriter(ScriptedLLM(["Điều 5 hợp đồng theo Điều 62 khoản 2"]), "rewrite")
    rewrite = await rewriter.rewrite("điều 5 hợp đồng ghi vậy đúng không")
    assert rewrite.rewritten == "Điều 5 hợp đồng theo"
    assert rewrite.removed_numbers == ["Điều 62", "khoản 2"]


async def test_pipeline_reports_the_rewrite_step() -> None:
    base = await build_pipeline([])
    pipeline = AnswerPipeline(
        base.retriever,
        ScriptedLLM(["Đúng [Điều 2]."]),
        top_k=2,
        rewriter=QueryRewriter(ScriptedLLM(["hai"]), "rewrite"),
    )
    sink = RecordingEventSink()
    answer = await pipeline.run("câu hỏi", RunEmitter(sink, SystemClock(), "r1"))
    assert answer.retrieved[0].article_no == 2
    kinds = [
        e.block.kind
        for e in sink.events
        if isinstance(e, BlockStart) and isinstance(e.block, StepBlock)
    ]
    assert kinds == ["rewrite_query", "search_law"]
