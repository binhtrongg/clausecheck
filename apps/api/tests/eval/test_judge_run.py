"""The unattended judge run: backoff, quota pauses, resume, dry run and agreement."""

import json
import logging
from pathlib import Path

import pytest
from eval.judge.identity import JudgeIdentity
from eval.judge.pacing import RetryPolicy
from eval.judge.pool import pending
from eval.judge.runs import read_records
from eval.runners import judge_agreement, judge_run
from eval.runners.judge_common import Finished, RunOptions, grade

from app.config import Settings
from ports.errors import PortError, ProviderBusyError, RateLimitedError
from tests.eval.judge_support import FakeTime, JudgeModel, write_report

JUDGE = JudgeIdentity("openai_compatible@local", "m2")


@pytest.fixture(autouse=True)
def _local_judge(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setitem(Settings.model_config, "env_file", None)
    monkeypatch.setenv("CLAUSECHECK_JUDGE_PROVIDER", "openai_compatible")
    monkeypatch.setenv("CLAUSECHECK_JUDGE_BASE_URL", "http://127.0.0.1:1/v1")
    monkeypatch.setenv("CLAUSECHECK_JUDGE_MODEL", "m2")
    monkeypatch.setattr(judge_run, "REPORTS", tmp_path)
    monkeypatch.setattr(judge_agreement, "REPORTS", tmp_path)


def _policy(**changes: int) -> RetryPolicy:
    values = {"max_retries": 5, "quota_streak": 10, **changes}
    return RetryPolicy(
        max_retries=values["max_retries"],
        backoff_s=5,
        max_backoff_s=300,
        quota_streak=values["quota_streak"],
        quota_pause_s=900,
    )


def _options(policy: RetryPolicy, max_wait_s: float | None = None) -> RunOptions:
    return RunOptions(concurrency=1, interval_s=1, max_wait_s=max_wait_s, policy=policy)


async def _grade(
    tmp_path: Path,
    model: JudgeModel,
    time: FakeTime,
    options: RunOptions,
    *,
    count: int = 3,
    failed_only: bool = False,
) -> tuple[Finished, judge_run.Plan]:
    if not (tmp_path / "answers.json").exists():
        write_report(tmp_path, count)
    planned = judge_run.plan(["answers.json"], JUDGE, allow=False)
    left = pending(planned.items, failed_only=failed_only)
    finished = await grade(model, JUDGE, left, planned.directory, options, time.timer())
    return finished, planned


async def test_retry_after_is_obeyed(tmp_path: Path) -> None:
    time = FakeTime()
    model = JudgeModel([RateLimitedError("x", retry_after=42)])

    finished, _ = await _grade(tmp_path, model, time, _options(_policy()), count=1)

    assert (finished.outcome.graded, finished.rate_limits, finished.waited_s) == (1, 1, 42)
    assert time.sleeps == [42]


async def test_without_retry_after_the_backoff_grows_with_jitter(tmp_path: Path) -> None:
    time = FakeTime()
    model = JudgeModel([ProviderBusyError("x")] * 3)

    await _grade(tmp_path, model, time, _options(_policy()), count=1)

    for waited, ceiling in zip(time.sleeps, [5, 10, 20], strict=True):
        assert ceiling / 2 <= waited <= ceiling


async def test_a_sample_out_of_retries_is_a_judge_error_without_a_score(tmp_path: Path) -> None:
    model = JudgeModel([ProviderBusyError("x")] * 3)

    finished, planned = await _grade(tmp_path, model, FakeTime(), _options(_policy(max_retries=2)))

    store = planned.items[0].store
    assert (finished.outcome.graded, finished.outcome.errors) == (2, 1)
    assert planned.items[0].question_id not in store.done()
    assert store.failed() == {planned.items[0].question_id: "unavailable"}
    assert model.calls == 5  # three tries of the first sample, one of each other


async def test_an_invalid_reply_is_recorded_and_never_scored(tmp_path: Path) -> None:
    model = JudgeModel(["not json"] * 3)

    finished, planned = await _grade(tmp_path, model, FakeTime(), _options(_policy()), count=1)

    assert (finished.outcome.graded, finished.outcome.errors) == (0, 1)
    assert read_records(planned.items[0].store.records) == []
    judge_run.write_pages(planned, JUDGE)
    page = planned.items[0].store.records.with_suffix(".md").read_text(encoding="utf-8")
    assert page.startswith("Judge: `openai_compatible@local/m2`")
    assert "bị loại khỏi điểm: 1" in page and "| tất cả | 0 |" in page


async def test_many_rate_limited_samples_in_a_row_bring_a_long_pause(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    time = FakeTime()
    model = JudgeModel([RateLimitedError("x", retry_after=1)] * 3)

    with caplog.at_level(logging.INFO):
        finished, planned = await _grade(
            tmp_path, model, time, _options(_policy(max_retries=0, quota_streak=3))
        )

    assert finished.outcome.errors == 3
    assert max(time.sleeps) <= 1  # the pause comes after the third; nothing is left to wait
    assert finished.waited_s == 902
    assert "đang chờ quota" in caplog.text
    assert (planned.directory / "status.json").exists()


async def test_the_run_goes_on_by_itself_after_the_long_pause(tmp_path: Path) -> None:
    time = FakeTime()
    model = JudgeModel([RateLimitedError("x", retry_after=1)] * 2)

    finished, _ = await _grade(
        tmp_path, model, time, _options(_policy(max_retries=0, quota_streak=2))
    )

    assert (finished.outcome.errors, finished.outcome.graded) == (2, 1)
    assert 900 in time.sleeps


async def test_the_total_wait_is_limited_and_the_rest_stays_to_do(tmp_path: Path) -> None:
    model = JudgeModel([RateLimitedError("x", retry_after=100)])

    finished, planned = await _grade(
        tmp_path, model, FakeTime(), _options(_policy(), max_wait_s=50)
    )

    assert finished.outcome.stopped is not None and model.calls == 1
    assert len(pending(planned.items)) == 3
    assert planned.items[0].store.failed() == {}


async def test_a_rerun_grades_only_what_has_no_result(tmp_path: Path) -> None:
    broken = PortError("x")
    first = JudgeModel([_valid_first(tmp_path), broken, RateLimitedError("x", retry_after=100)])
    stopped, planned = await _grade(tmp_path, first, FakeTime(), _options(_policy(), max_wait_s=50))
    assert (stopped.outcome.graded, stopped.outcome.errors) == (1, 1)

    failed_only = JudgeModel()
    again, _ = await _grade(
        tmp_path, failed_only, FakeTime(), _options(_policy()), failed_only=True
    )
    assert (again.outcome.graded, failed_only.calls) == (1, 1)

    rest = JudgeModel()
    await _grade(tmp_path, rest, FakeTime(), _options(_policy()))
    assert rest.calls == 1
    assert pending(planned.items) == []
    assert planned.items[0].store.failed() == {}


def _valid_first(tmp_path: Path) -> str:
    """The reply the first sample of the report expects."""
    write_report(tmp_path)
    case = judge_run.plan(["answers.json"], JUDGE, allow=False).items[0].case
    points = ",".join(
        f'{{"index": {i}, "verdict": "missing", "evidence": ""}}'
        for i in range(1, len(case.key_points) + 1)
    )
    return (
        '{"behavior_ok": true, "behavior_reason": "r", "key_points": [' + points + "], "
        '"must_not_say_violations": [], "citations_ok": true, "citations_reason": "r"}'
    )


async def test_neither_answers_nor_judgements_are_logged(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO):
        await _grade(tmp_path, JudgeModel(), FakeTime(), _options(_policy()))

    assert "[3/3]" in caplog.text and "BÍ MẬT" not in caplog.text


def test_the_dry_run_counts_without_calling_or_writing(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_report(tmp_path)

    def forbidden(settings: Settings) -> None:
        raise AssertionError("the dry run built a judge")

    monkeypatch.setattr(judge_run, "judge_llm", forbidden)
    with caplog.at_level(logging.INFO):
        judge_run.main(["answers.json", "--dry-run"])

    assert "Mẫu: 3; đã có kết quả: 0; sẽ chấm: 3 (1 lượt/mẫu)." in caplog.text
    assert "Số lời gọi judge: 3, tối đa 15" in caplog.text
    assert "2 luồng" in caplog.text
    assert [p.name for p in tmp_path.iterdir()] == ["answers.json"]


def test_a_frozen_report_is_refused_without_the_flag(tmp_path: Path) -> None:
    write_report(tmp_path, split="test")

    with pytest.raises(SystemExit, match="--allow-new-judge"):
        judge_run.main(["answers.json", "--dry-run"])


def test_the_command_grades_and_reports_then_has_nothing_left(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    write_report(tmp_path, count=2)
    model = JudgeModel()
    monkeypatch.setattr(judge_run, "judge_llm", lambda settings: model)

    with caplog.at_level(logging.INFO):
        judge_run.main(["answers.json", "--min-interval", "0"])
        judge_run.main(["answers.json", "--min-interval", "0"])

    assert model.calls == 2
    assert "lỗi judge còn lại: 0; số lần 429: 0" in caplog.text
    assert len(list(tmp_path.glob("run-*-judge/answers.md"))) == 1


def test_agreement_grades_the_old_samples_and_compares(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_report(tmp_path, count=2)
    model = JudgeModel()
    monkeypatch.setattr(judge_agreement, "judge_llm", lambda settings: model)
    planned = judge_run.plan(["answers.json"], JUDGE, allow=False)
    old = tmp_path / "old.jsonl"
    old.write_text(_old_records(planned), encoding="utf-8")

    judge_agreement.main([str(old), "--min-interval", "0"])

    page = next(tmp_path.glob("agreement-*-judge/old.*.md")).read_text(encoding="utf-8")
    assert page.startswith("Judge: `openai_compatible@local/m2` so với `cerebras/gpt-oss-120b`")
    assert "So được 2 câu" in page and "## Ma trận nhầm: behavior_ok" in page
    assert "| behavior_ok | 2 | 0.50 |" in page
    assert model.calls == 2


def _old_records(planned: judge_run.Plan) -> str:
    """Records of an earlier judge: it disagrees on behavior_ok of the first sample."""
    rows = []
    for number, item in enumerate(planned.items):
        points = [
            {"index": i, "verdict": "missing", "evidence": ""}
            for i in range(1, len(item.case.key_points) + 1)
        ]
        judgement = {
            "behavior_ok": number > 0,
            "behavior_reason": "r",
            "key_points": points,
            "violations": [],
            "citations_ok": True,
            "citations_reason": "r",
        }
        rows.append(
            json.dumps(
                {
                    "pass_no": 1,
                    "question_id": item.question_id,
                    "run_report": item.run_report,
                    "rubric_version": "judge-v2",
                    "provider": "cerebras",
                    "model": "gpt-oss-120b",
                    "attempts": 1,
                    "input_tokens": 0,
                    "output_tokens": 0,
                    "cost_usd": 0,
                    "seconds": 1,
                    "judgement": judgement,
                    "overall": "fail",
                }
            )
        )
    return "\n".join(rows) + "\n"
