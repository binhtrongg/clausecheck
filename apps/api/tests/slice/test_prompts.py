"""The answer prompt: limited markdown, two kinds of refusal, a fixed first message."""

from datetime import UTC, datetime

import pytest

from adapters.fakes.clock import FixedClock
from adapters.fakes.event_sink import RecordingEventSink
from adapters.fakes.llm import ScriptedLLM
from agent.answer import AnswerPipeline
from agent.citations import find_citations
from agent.draft import UNCITED_FALLBACK
from agent.prompts import (
    PROMPT_VERSION,
    REFUSAL_PREFIX,
    REFUSAL_PREFIXES,
    SYSTEM_PROMPT,
    UNLAWFUL_PREFIX,
    is_refusal,
    user_prompt,
)
from events.emitter import RunEmitter
from tests.slice.support import build_pipeline

EMITTER_CLOCK = FixedClock(datetime(2026, 12, 9, tzinfo=UTC))


async def pipeline_with(
    replies: list[str], *, stream: bool = False
) -> tuple[AnswerPipeline, ScriptedLLM]:
    base = await build_pipeline([])
    llm = ScriptedLLM(replies)
    return AnswerPipeline(base.retriever, llm, top_k=2, stream=stream), llm


def emitter() -> RunEmitter:
    return RunEmitter(RecordingEventSink(), EMITTER_CLOCK, "r")


def test_the_prompt_allows_limited_markdown_and_forbids_the_rest() -> None:
    assert "**chữ đậm**" in SYSTEM_PROMPT and "*chữ nghiêng*" in SYSTEM_PROMPT
    assert "danh sách ngắn" in SYSTEM_PROMPT
    for forbidden in ("tiêu đề", "bảng", "ảnh", "liên kết", "HTML", "khối mã"):
        assert forbidden in SYSTEM_PROMPT.split("Không dùng", 1)[1], forbidden


def test_the_citation_format_is_kept_and_still_parses() -> None:
    assert "[Điều 25, khoản 2]" in SYSTEM_PROMPT
    found = find_citations("Thử việc tối đa **60 ngày** [Điều 25, khoản 2].")
    assert [(c.article_no, c.clause_no) for c in found] == [(25, "2")]


def test_the_prompt_addresses_the_user_neutrally() -> None:
    assert 'Xưng hô "bạn" hoặc không xưng hô' in SYSTEM_PROMPT
    assert "không đoán giới tính" in SYSTEM_PROMPT


def test_the_two_refusals_are_different_and_each_has_its_own_use() -> None:
    assert REFUSAL_PREFIX != UNLAWFUL_PREFIX
    assert not UNLAWFUL_PREFIX.startswith(REFUSAL_PREFIX)
    rule = SYSTEM_PROMPT.split(f'"{REFUSAL_PREFIX}"', 1)[1].split(f'"{UNLAWFUL_PREFIX}"')[0]
    assert "không dùng cho yêu cầu làm điều trái pháp luật" in rule
    unlawful = SYSTEM_PROMPT.split(f'"{UNLAWFUL_PREFIX}"', 1)[1]
    assert "trái pháp luật" in unlawful and "quyền của người lao động" in unlawful


@pytest.mark.parametrize("prefix", REFUSAL_PREFIXES)
def test_either_refusal_is_a_refusal_only_at_the_start(prefix: str) -> None:
    assert is_refusal(f"  {prefix}: lý do")
    assert not is_refusal(f"Tôi nghĩ rằng {prefix} là đúng")
    assert not is_refusal("Thử việc tối đa 60 ngày")


@pytest.mark.parametrize("stream", [False, True])
async def test_an_unlawful_request_refusal_needs_no_citation_and_is_not_retried(
    stream: bool,
) -> None:
    text = f"{UNLAWFUL_PREFIX}: làm giả hợp đồng là hành vi trái pháp luật. Bạn có quyền yêu cầu."
    pipeline, llm = await pipeline_with([text, "không dùng đến"], stream=stream)
    answer = await pipeline.run("hỏi", emitter())
    assert (answer.text, answer.llm_calls, answer.rejected_text) == (text, 1, None)
    assert len(llm.requests) == 1


async def test_the_insufficient_grounds_fallback_is_not_the_unlawful_refusal() -> None:
    pipeline, _ = await pipeline_with(["Không dẫn gì.", "Vẫn không dẫn."])
    answer = await pipeline.run("hỏi", emitter())
    assert answer.text == UNCITED_FALLBACK
    assert answer.text.startswith(REFUSAL_PREFIX) and UNLAWFUL_PREFIX not in answer.text


async def test_the_first_message_is_the_same_for_every_question() -> None:
    pipeline, llm = await pipeline_with(["Đúng [Điều 2].", "Đúng [Điều 2]."])
    await pipeline.run("Câu hỏi thứ nhất của Nguyễn Văn A", emitter())
    await pipeline.run("Một câu hỏi khác hẳn của Trần Thị B", emitter())
    first, second = llm.requests
    assert first[0] == second[0] and first[0].content == SYSTEM_PROMPT
    assert first[-1] != second[-1]  # only the last message carries the question


def test_nothing_that_varies_is_in_the_system_prompt() -> None:
    assert user_prompt("câu hỏi riêng", []) != SYSTEM_PROMPT
    assert "2026" not in SYSTEM_PROMPT and "{" not in SYSTEM_PROMPT


def test_the_prompt_version_names_this_prompt() -> None:
    assert PROMPT_VERSION == "answer-v3"


def test_a_refusal_stops_after_the_reason_and_a_partial_answer_names_the_gap() -> None:
    assert "thì dừng sau lý do" in SYSTEM_PROMPT
    assert "Không kể thêm nội dung" in SYSTEM_PROMPT
    assert "không dùng giọng khẳng định tuyệt đối" in SYSTEM_PROMPT
    assert "phần nào chưa có căn cứ" in SYSTEM_PROMPT
