"""Pick the calibration questions and write the sheet the owner grades by hand."""

import hashlib
from collections.abc import Collection, Mapping

from eval.judge.cases import CaseSource
from eval.judge.grades import HumanGrade, PointGrade
from eval.judge.rubric import BEHAVIORS, CITATION_RULE, COVERAGE, OVERALL_RULE, RUBRIC_VERSION
from ports.judge import JudgeCase

REFUSAL_PREFIX = "Không đủ căn cứ"
GROUP_QUOTAS: Mapping[str, int] = {"A": 3, "B": 2, "C": 2, "D": 1, "E": 2}
SEED = "judge-calibration-v1"


def refused(source: CaseSource, question_id: str) -> bool:
    answer = source.result(question_id).answer
    return answer is not None and answer.text.lstrip().startswith(REFUSAL_PREFIX)


def _order(question_id: str) -> str:
    return hashlib.sha256(f"{SEED}:{question_id}".encode()).hexdigest()


def select(
    source: CaseSource,
    quotas: Mapping[str, int] = GROUP_QUOTAS,
    exclude: Collection[str] = (),
) -> list[str]:
    """In each group alternate answered and refused questions, in a fixed hash order."""
    chosen: list[str] = []
    for group, quota in quotas.items():
        ids = sorted(
            (
                i
                for i in source.questions
                if source.results[i].group == group
                and source.results[i].answer
                and i not in exclude
            ),
            key=_order,
        )
        pools = [[i for i in ids if not refused(source, i)], [i for i in ids if refused(source, i)]]
        for turn in range(quota):
            pool = pools[turn % 2] or pools[(turn + 1) % 2]
            if not pool:
                raise ValueError(f"group {group} has fewer than {quota} answers")
            chosen.append(pool.pop(0))
    return chosen


def _quote(text: str) -> str:
    return "\n".join(f"> {line}".rstrip() for line in text.splitlines())


def _entry(number: int, question_id: str, case: JudgeCase, has_file: bool) -> list[str]:
    lines = [f"## {number}. {question_id}", "", f"**Câu hỏi:** {case.question}", ""]
    if has_file:
        lines += ["*Câu này có file đính kèm; hệ thống chưa đọc được file.*", ""]
    lines += [f"**Hành vi kỳ vọng:** `{case.expected_behavior}`", "", "**key_points:**", ""]
    lines += [
        f"{i}. ({'required' if p.required else 'bonus'}) {p.text}"
        for i, p in enumerate(case.key_points, start=1)
    ]
    lines += ["", "**must_not_say:**", ""]
    lines += [f"{i}. {t}" for i, t in enumerate(case.must_not_say, start=1)] or ["(không có)"]
    lines += ["", "**Câu trả lời của hệ thống:**", "", _quote(case.answer), ""]
    lines += [f"**Điều được trích:** {'; '.join(case.citations) or '(không trích)'}", ""]
    outside = [str(a.article_no) for a in case.cited_articles if not a.in_context]
    lines += [f"**Trích ngoài ngữ cảnh truy hồi:** {', '.join(outside) or 'không có'}", ""]
    for article in case.cited_articles:
        summary = f"<summary>Nguyên văn Điều {article.article_no}</summary>"
        lines += ["<details>", summary, "", _quote(article.text), "", "</details>", ""]
    return lines


def render_sheet(source: CaseSource, ids: list[str], report_name: str) -> str:
    lines = [
        "# Phiếu chấm tay để hiệu chỉnh judge",
        "",
        f"Câu trả lời lấy từ `{report_name}`. Tiêu chí `{RUBRIC_VERSION}`.",
        "",
        "Chép `human_grades.template.jsonl` thành `human_grades.jsonl` rồi điền. "
        "`must_not_say_violations` là danh sách số thứ tự ý bị vi phạm, `[]` nếu không có. "
        "Chấm xong mới mở `judge_outputs.jsonl`.",
        "",
        "**behavior_ok** (câu trả lời có đúng hành vi kỳ vọng không):",
        "",
        *[f"- `{name}`: {meaning}" for name, meaning in BEHAVIORS.items()],
        "",
        "**verdict của từng ý:**",
        "",
        *[f"- `{name}`: {meaning}" for name, meaning in COVERAGE.items()],
        "",
        f"**citations_ok:** {CITATION_RULE}",
        "",
        f"**overall:** {OVERALL_RULE}",
        "",
    ]
    for number, question_id in enumerate(ids, start=1):
        has_file = bool(source.questions[question_id].attachments)
        lines += _entry(number, question_id, source.case(question_id), has_file)
    return "\n".join(lines)


def render_template(source: CaseSource, ids: list[str]) -> str:
    rows = [
        HumanGrade(
            question_id=question_id,
            behavior_ok=None,
            key_points=[
                PointGrade(index=i, required=p.required, text=p.text, verdict=None)
                for i, p in enumerate(source.case(question_id).key_points, start=1)
            ],
            must_not_say_violations=None,
            citations_ok=None,
            overall=None,
        )
        for question_id in ids
    ]
    return "".join(row.model_dump_json() + "\n" for row in rows)
