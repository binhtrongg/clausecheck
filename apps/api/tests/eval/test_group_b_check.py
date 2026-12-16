"""Code-based Group B numeric tolerance & no-money checks and report rendering."""

from datetime import UTC, datetime

from eval.judge.runs import JudgeRecord
from eval.metrics.group_b import check_group_b, extract_values
from eval.runners.oracle_score import Scored
from eval.runners.report import AnswerRecord, QuestionResult, Report, RunConfig, Usage
from eval.runners.shipping_report import Judged, render
from golden_models import Tolerance

from ports.judge import Judgement, PointVerdict


def test_extract_values_handles_vietnamese_currency_days_and_hours() -> None:
    assert extract_values("Trợ cấp **22.500.000 đồng** (15 triệu).", "dong") == (
        22_500_000.0,
        15_000_000.0,
    )
    assert extract_values("Mức sàn là **15,3 triệu đồng** (hoặc 900k).", "dong") == (
        15_300_000.0,
        900_000.0,
    )
    assert extract_values("Làm thêm nhận **259.615 đồng**; tỷ lệ 150%.", "dong") == (259_615.0,)
    assert extract_values("1,2 tỷ đồng", "dong") == (1_200_000_000.0,)
    assert extract_values("Ngày 01/07/2026: nghỉ **14** ngày phép.", "ngay") == (14.0,)
    assert extract_values("Tối đa **40 giờ làm thêm** (40 tiếng).", "gio") == (40.0,)


def test_check_group_b_supports_numeric_tolerance_and_money_warning() -> None:
    ok = check_group_b(
        "hB06",
        "Mức tối thiểu là **21,25 triệu đồng**.",
        21_250_000,
        "dong",
        Tolerance(type="abs", value=0),
    )
    assert ok is not None and ok.passed and ok.matched_value == 21_250_000.0

    miss = check_group_b(
        "hB02",
        "Tổng là 96.000.000 đồng.",
        80_000_000,
        "dong",
        Tolerance(type="abs", value=0),
    )
    assert miss is not None and not miss.passed

    clean_clarify = check_group_b(
        "hB08",
        "Cần hỏi lại thời gian đóng BHTN và tiền lương bình quân 6 tháng.",
        None,
        None,
        None,
        ["no_money_amount"],
    )
    assert clean_clarify is not None and clean_clarify.passed

    flagged_clarify = check_group_b(
        "hB08",
        "Ước tính nhận khoảng 25.000.000 đồng.",
        None,
        None,
        None,
        ["no_money_amount"],
    )
    assert flagged_clarify is not None and not flagged_clarify.passed


def test_shipping_report_renders_group_b_checks_and_split_note() -> None:
    report = Report(
        started_at=datetime(2026, 12, 16, tzinfo=UTC),
        config=RunConfig(
            split="heldout_v2",
            embedder_provider="cloudflare",
            embedder_id="@cf/baai/bge-m3",
            embedder_dim=1024,
            generator_provider="deepseek",
            generator_model="deepseek-flash",
            reranker="none",
            vector_store="memory",
            top_k=5,
            chunking="clause",
            prompt_version="answer-v4",
            agent="shipping_v2 profile, planner=False, tool_step_reasoning=default: plan-v0",
            streaming=True,
            git_commit="abc",
            judge="cerebras/gpt-oss-120b",
        ),
        usage=Usage(
            estimated_usd=0.0,
            cost_usd=0.01,
            session_usd=0.01,
            requests=1,
            input_tokens=10,
            output_tokens=10,
            neurons=0.0,
            neurons_today=0.0,
        ),
        stopped_early=None,
        summary=[],
        misses=[],
        results=[
            QuestionResult(
                id="hB01",
                group="B",
                expected=[46],
                ranked=[46],
                label_verified=True,
                answer=AnswerRecord(
                    id="hB01",
                    text="33.000.000 đồng [Điều 46, khoản 1].",
                    citations=["Điều 46 khoản 1"],
                    ungrounded=[],
                    rejected_text=None,
                    llm_calls=1,
                    input_tokens=10,
                    output_tokens=10,
                    attachment_ignored=False,
                    context=[46],
                ),
            )
        ],
    )
    judgement = Judgement(
        behavior_ok=True,
        behavior_reason="ok",
        key_points=[PointVerdict(index=1, verdict="covered", evidence="33.000.000 đồng")],
        violations=[],
        citations_ok=True,
        citations_reason="ok",
    )
    checked = check_group_b(
        "hB01",
        "33.000.000 đồng",
        33_000_000,
        "dong",
        Tolerance(type="abs", value=0),
    )
    assert checked is not None
    judged = Judged(
        scores={
            "hB01": Scored(
                soft=1.0, behavior_ok=True, refused=False, violations=0, citations_ok=True
            )
        },
        records={
            "hB01": JudgeRecord(
                pass_no=1,
                question_id="hB01",
                run_report="r.json",
                rubric_version="judge-v2",
                provider="cerebras",
                model="gpt-oss-120b",
                attempts=1,
                evidence_retries=0,
                input_tokens=1,
                output_tokens=1,
                cost_usd=0.001,
                seconds=1.0,
                judgement=judgement,
                overall="pass",
            )
        },
        group_b_checks=(checked,),
    )
    text = render(report, judged, 0.01, 0.001)
    assert "Kiểm tra số liệu nhóm B bằng code (không đổi điểm mềm/overall): 1/1" in text
    assert "hB01=ok" in text
    assert "q311, q312" not in text
