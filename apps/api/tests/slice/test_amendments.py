"""Pending amendments: notices appear for touched articles only, and only when switched on."""

import json
from datetime import UTC, datetime
from pathlib import Path

from adapters.fakes.clock import FixedClock
from adapters.fakes.event_sink import RecordingEventSink
from adapters.fakes.llm import ScriptedLLM
from agent.amendments import UNVERIFIED_NOTE, PendingAmendments, load_pending
from agent.answer import AnswerPipeline
from events.emitter import RunEmitter
from tests.slice.support import build_pipeline

BEFORE = FixedClock(datetime(2026, 12, 9, tzinfo=UTC))
AFTER = FixedClock(datetime(2027, 3, 2, tzinfo=UTC))

SAMPLE = {
    "_note": "extra keys are ignored",
    "pending": [
        {
            "id": "pa-1",
            "law_number": "52/2026/QH16",
            "date_adopted": "2026-11-21",
            "effective_date": "2027-03-01",
            "affected_articles": [
                {"article_no": 1, "reason": "thêm ngày nghỉ", "verified": False},
                {"article_no": 5, "reason": "điều khác", "verified": False},
            ],
            "sources": ["ignored"],
        },
        {
            "id": "pa-2",
            "law_number": "99/2026/QH16",
            "date_adopted": "2026-11-01",
            "effective_date": "2027-06-01",
            "affected_articles": [{"article_no": 1, "reason": "đã đối chiếu", "verified": True}],
        },
    ],
}


def _amendments(tmp_path: Path, clock: FixedClock = BEFORE) -> PendingAmendments:
    path = tmp_path / "pending.json"
    path.write_text(json.dumps(SAMPLE), encoding="utf-8")
    return PendingAmendments(load_pending(path), clock)


def test_notice_lists_only_the_articles_that_were_asked_about(tmp_path: Path) -> None:
    (notice,) = _amendments(tmp_path).notices_for([5, 7])
    assert notice.amendment_id == "pa-1"
    assert "Điều 5: điều khác" in notice.text
    assert "Điều 1" not in notice.text
    assert "01/03/2027" in notice.text
    assert "chưa nằm trong văn bản hợp nhất" in notice.text


def test_unverified_notice_carries_a_caveat_and_verified_one_does_not(tmp_path: Path) -> None:
    unverified, verified = _amendments(tmp_path).notices_for([1])
    assert UNVERIFIED_NOTE in unverified.text
    assert UNVERIFIED_NOTE not in verified.text


def test_no_notice_for_untouched_articles(tmp_path: Path) -> None:
    assert _amendments(tmp_path).notices_for([2, 3]) == ()


def test_after_the_effective_date_the_notice_says_the_corpus_may_be_stale(tmp_path: Path) -> None:
    first, _ = _amendments(tmp_path, AFTER).notices_for([1])
    assert "chưa nằm trong văn bản hợp nhất" not in first.text
    assert "có thể chưa cập nhật" in first.text


async def _ask(pipeline: AnswerPipeline, llm: ScriptedLLM) -> str:
    await pipeline.run("hỏi", RunEmitter(RecordingEventSink(), BEFORE, "r1"))
    return llm.requests[0][-1].content


async def test_prompt_has_the_notice_when_on_and_is_unchanged_when_off(tmp_path: Path) -> None:
    base = await build_pipeline([])
    off_llm = ScriptedLLM(["Đúng [Điều 1, khoản 1]."])
    off = AnswerPipeline(base.retriever, off_llm, top_k=2)
    on_llm = ScriptedLLM(["Đúng [Điều 1, khoản 1]."])
    on = AnswerPipeline(base.retriever, on_llm, top_k=2, amendments=_amendments(tmp_path))
    prompt_off = await _ask(off, off_llm)
    prompt_on = await _ask(on, on_llm)
    assert "52/2026/QH16" not in prompt_off
    assert "Sửa đổi sắp có hiệu lực" not in prompt_off
    assert prompt_on.startswith(prompt_off.split("\n\nCâu hỏi:")[0])
    assert "52/2026/QH16" in prompt_on
    assert prompt_on.endswith("Câu hỏi: hỏi")


async def test_answer_records_which_amendments_were_attached(tmp_path: Path) -> None:
    base = await build_pipeline([])
    llm = ScriptedLLM(["Đúng [Điều 1, khoản 1]."])
    pipeline = AnswerPipeline(base.retriever, llm, top_k=2, amendments=_amendments(tmp_path))
    answer = await pipeline.run("hỏi", RunEmitter(RecordingEventSink(), BEFORE, "r1"))
    assert answer.amendment_ids == ("pa-1", "pa-2")


def test_the_real_pending_file_parses() -> None:
    path = Path(__file__).parents[4] / "data/laws/notes/pending_amendments.json"
    assert load_pending(path)
