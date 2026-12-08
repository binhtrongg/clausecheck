"""Compare retrieval reports with a baseline and write a readable page.

From apps/api: PYTHONPATH=.:../.. uv run python -m eval.runners.compare OUT BASE CANDIDATE...
"""

import argparse
from collections.abc import Sequence
from pathlib import Path

from eval.metrics.compare import compare
from eval.metrics.retrieval import Ranking, recall_at_k
from eval.runners.report import Report

KS = (5, 10, 20, 50)


def rankings(report: Report) -> list[Ranking]:
    return [Ranking.model_validate(r.model_dump()) for r in report.results]


def _summary(name: str, report: Report) -> list[str]:
    lines = [f"## {name}", "", "| Nhóm | " + " | ".join(f"recall@{k} / hit@{k}" for k in KS) + " |"]
    lines.append("|---" * (len(KS) + 1) + "|")
    for score in report.summary:
        cells = [f"{score.recall[k]:.3f} / {score.hit_rate[k]:.3f}" for k in KS]
        lines.append(f"| {score.group} | " + " | ".join(cells) + " |")
    return [*lines, ""]


def changes(baseline: Report, candidate: Report) -> list[str]:
    lines = ["| k | Tốt lên | Giữ nguyên | Tệ đi | Câu tệ đi |", "|---|---|---|---|---|"]
    for k in KS:
        change = compare(rankings(baseline), rankings(candidate), k)
        worse = ", ".join(change.worse) or "không có"
        counts = f"{len(change.better)} | {len(change.same)} | {len(change.worse)}"
        lines.append(f"| {k} | {counts} | {worse} |")
    return [*lines, ""]


def _questions(baseline: Report, candidates: Sequence[Report]) -> list[str]:
    lines = ["## Từng câu", ""]
    for index, old in enumerate(baseline.results):
        new = [report.results[index] for report in candidates]
        recalls = [recall_at_k(r.expected, r.ranked, 5) for r in [old, *new]]
        shown = " → ".join("n/a" if v is None else f"{v:.2f}" for v in recalls)
        lines += [
            f"### {old.id} ({old.group}), recall@5: {shown}",
            "",
            f"- Gốc: {old.question}",
            f"- Viết lại: {new[0].rewritten}",
            "",
        ]
    return lines


def render(baseline: Report, candidates: Sequence[Report]) -> str:
    lines = ["# So sánh truy xuất trên tập dev", ""]
    lines += _summary("dense (câu gốc)", baseline)
    for report in candidates:
        lines += _summary(f"rewrite_mode = {report.config.rewrite_mode}", report)
        lines += changes(baseline, report)
    return "\n".join(lines + _questions(baseline, candidates))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidates", type=Path, nargs="+")
    args = parser.parse_args()
    reports = [
        Report.model_validate_json(path.read_text(encoding="utf-8"))
        for path in [args.baseline, *args.candidates]
    ]
    args.out.write_text(render(reports[0], reports[1:]), encoding="utf-8")


if __name__ == "__main__":
    main()
