"""A fake clock, a scripted judge model and a small answer report for the judge-run tests."""

import json
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from eval.judge.cases import GOLDEN_DIR
from eval.judge.pacing import Timer
from eval.runners.dataset import load_dev
from eval.runners.report import AnswerRecord, QuestionResult, Report, RunConfig, Usage

from ports.llm_client import ChatMessage, LLMResponse


class FakeTime:
    """Sleeping advances the clock at once."""

    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds

    def timer(self) -> Timer:
        return Timer(lambda: self.now, self.sleep)


def good_reply(messages: Sequence[ChatMessage]) -> str:
    """A valid judgement for whatever case is in the prompt: every point missing."""
    points = messages[1].content.split("<key_points>\n")[1].split("\n</key_points>")[0]
    return json.dumps(
        {
            "behavior_ok": True,
            "behavior_reason": "r",
            "key_points": [
                {"index": i, "verdict": "missing", "evidence": ""}
                for i in range(1, len(points.splitlines()) + 1)
            ],
            "must_not_say_violations": [],
            "citations_ok": True,
            "citations_reason": "r",
        }
    )


class JudgeModel:
    """Raises or says what the script holds, call by call, then judges properly."""

    model_id = "m2"

    def __init__(self, script: Sequence[Exception | str] = ()) -> None:
        self.script = list(script)
        self.calls = 0

    async def complete(self, messages: Sequence[ChatMessage]) -> LLMResponse:
        self.calls += 1
        step = self.script.pop(0) if self.script else good_reply(messages)
        if isinstance(step, Exception):
            raise step
        return LLMResponse(text=step, input_tokens=1, output_tokens=1)


def write_report(directory: Path, count: int = 3, split: str = "dev") -> str:
    """An answer report over the first `count` dev questions without an attachment."""
    questions = [q for q in load_dev(GOLDEN_DIR) if not q.attachments][:count]
    results = [
        QuestionResult(
            id=q.id,
            group=q.group,
            expected=q.expected,
            ranked=[],
            label_verified=q.label_verified,
            answer=AnswerRecord(
                id=q.id,
                text="BÍ MẬT câu trả lời",
                citations=[],
                ungrounded=[],
                rejected_text=None,
                llm_calls=1,
                input_tokens=0,
                output_tokens=0,
                attachment_ignored=False,
            ),
        )
        for q in questions
    ]
    config = RunConfig(
        embedder_provider="none",
        embedder_id="e",
        embedder_dim=0,
        generator_provider="deepseek",
        generator_model="g",
        reranker="none",
        vector_store="none",
        top_k=5,
        chunking="c",
        prompt_version="p",
        git_commit="abc",
        split=split,
    )
    usage = Usage(
        estimated_usd=0,
        cost_usd=0,
        session_usd=0,
        requests=0,
        input_tokens=0,
        output_tokens=0,
        neurons=0,
        neurons_today=0,
    )
    report = Report(
        started_at=datetime(2026, 12, 10, tzinfo=UTC),
        config=config,
        usage=usage,
        stopped_early=None,
        summary=[],
        misses=[],
        results=results,
    )
    (directory / "answers.json").write_text(report.model_dump_json(), encoding="utf-8")
    return "answers.json"
