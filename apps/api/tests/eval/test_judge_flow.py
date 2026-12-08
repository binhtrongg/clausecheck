"""run-judge and compare end to end with a scripted judge."""

import json
from pathlib import Path

from eval.judge.compare import render
from eval.judge.grades import HumanGrade, PointGrade
from eval.judge.llm_judge import LLMJudge
from eval.judge.runs import read_records, run_passes, self_agreement

from adapters.fakes.llm import ScriptedLLM
from ports.judge import JudgeCase, RubricPoint

CASE = JudgeCase("q", "answer", [RubricPoint("ý", True)], ["cấm"], "a", [], [])


def _reply(verdict: str) -> str:
    return json.dumps(
        {
            "behavior_ok": True,
            "behavior_reason": "r",
            "key_points": [
                {"index": 1, "verdict": verdict, "evidence": "a" if verdict != "missing" else ""}
            ],
            "must_not_say_violations": [],
            "citations_ok": True,
            "citations_reason": "r",
        }
    )


async def test_two_passes_are_saved_resumed_and_compared(tmp_path: Path) -> None:
    out = tmp_path / "outputs.jsonl"
    cases = {"q1": CASE}
    judge = LLMJudge(ScriptedLLM([_reply("covered"), _reply("missing")]))
    assert await run_passes(judge, cases, out, provider="p", run_report="r") == []
    # Nothing is judged twice: the scripted judge has no reply left.
    assert await run_passes(judge, cases, out, provider="p", run_report="r") == []
    records = read_records(out)
    assert [(r.pass_no, r.overall) for r in records] == [(1, "pass"), (2, "fail")]
    agreed = self_agreement(records, cases)
    assert (agreed["key_points"].raw, agreed["behavior_ok"].raw) == (0.0, 1.0)

    grade = HumanGrade(
        question_id="q1",
        behavior_ok=True,
        key_points=[PointGrade(index=1, required=True, text="ý", verdict="partial")],
        must_not_say_violations=[],
        citations_ok=True,
        overall="fail",
    )
    page = render([grade], records, cases)
    assert "ý 1 (ý): bạn `partial`, judge `covered`" in page
    assert "| q1 | 0.50 | 1.00 |" in page
    assert "không tính (một phía chỉ có một giá trị)" in page
    assert "overall bạn ghi lệch quy tắc ở:** q1" in page
