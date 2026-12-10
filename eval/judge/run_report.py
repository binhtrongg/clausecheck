"""The page of one report graded by `eval.runners.judge_run`."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from eval.judge.grades import soft_score
from eval.judge.identity import BASELINE, JudgeIdentity
from eval.judge.runs import JudgeRecord
from eval.runners.report import Report
from ports.judge import JudgeCase


@dataclass(frozen=True)
class GradedReport:
    name: str
    report: Report
    cases: Mapping[str, JudgeCase]
    records: Mapping[str, JudgeRecord]
    failed: Mapping[str, str]
    warning: str | None


def _row(group: str, ids: Sequence[str], graded: GradedReport) -> str:
    records = [graded.records[i] for i in ids]
    soft = []
    for i, record in zip(ids, records, strict=True):
        points = graded.cases[i].key_points
        value = soft_score(
            [(points[p.index - 1].required, p.verdict) for p in record.judgement.key_points]
        )
        if value is not None:
            soft.append(value)
    mean = f"{sum(soft) / len(soft):.3f}" if soft else "-"
    return (
        f"| {group} | {len(ids)} | {sum(r.judgement.behavior_ok for r in records)} | {mean} "
        f"| {sum(len(r.judgement.violations) for r in records)} "
        f"| {sum(r.judgement.citations_ok for r in records)} "
        f"| {sum(r.overall == 'pass' for r in records)} |"
    )


def render(graded: GradedReport, judge: JudgeIdentity) -> str:
    config = graded.report.config
    scored = [i for i in graded.cases if i in graded.records]
    missing = [i for i in graded.cases if i not in graded.records and i not in graded.failed]
    lines = [f"Judge: `{judge.id}`", "", f"# Chấm `{graded.name}`, tập {config.split}", ""]
    if graded.warning:
        lines += [f"**{graded.warning}**", ""]
    elif judge != BASELINE:
        lines += [f"Không so sánh trực tiếp với số chấm bằng `{BASELINE.id}`.", ""]
    lines += [
        f"Sinh `{config.generator_model}`, embedder `{config.embedder_id}`, rerank "
        f"`{config.reranker}`, git `{config.git_commit}`.",
        "",
        f"- Câu có câu trả lời: {len(graded.cases)}; được chấm: {len(scored)}.",
        f"- Lỗi judge, bị loại khỏi điểm: {len(graded.failed)} {sorted(graded.failed)}.",
        f"- Chưa chấm (lần chạy dừng giữa chừng), cũng không tính: {len(missing)} {missing}.",
        "",
        "| nhóm | n được chấm | behavior_ok | điểm mềm | vi phạm | citations_ok | đạt |",
        "|---|---|---|---|---|---|---|",
    ]
    groups = {r.id: r.group for r in graded.report.results}
    for group in sorted({groups[i] for i in scored}):
        lines.append(_row(group, [i for i in scored if groups[i] == group], graded))
    lines += [_row("tất cả", scored, graded), ""]
    return "\n".join(lines)
