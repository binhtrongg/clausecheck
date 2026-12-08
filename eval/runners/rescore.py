"""Add core recall to a saved report without retrieving again.

From apps/api: PYTHONPATH=.:../.. uv run python -m eval.runners.rescore REPORT OUT
"""

import argparse
from pathlib import Path

from eval.metrics.retrieval import GroupScore, Ranking, summarize
from eval.runners.dataset import DevQuestion, load_dev
from eval.runners.report import Report

GOLDEN_DIR = Path(__file__).resolve().parents[1] / "golden"
KS = (5, 10, 20, 50)


def rescore(report: Report, questions: list[DevQuestion]) -> list[GroupScore]:
    by_id = {q.id: q for q in questions}
    rankings: list[Ranking] = []
    for result in report.results:
        question = by_id[result.id]
        if question.expected != result.expected:
            raise ValueError(f"{result.id}: the labels changed since the report was made")
        rankings.append(
            Ranking(
                id=result.id,
                group=result.group,
                expected=result.expected,
                core=question.core,
                ranked=result.ranked,
            )
        )
    return summarize(rankings, KS)


def render(source: str, scores: list[GroupScore], questions: list[DevQuestion]) -> str:
    reviewed = [q.id for q in questions if q.expected and q.roles_reviewed]
    pending = [q.id for q in questions if q.expected and not q.roles_reviewed]
    lines = [
        "# Full recall và core recall trên tập dev",
        "",
        f"Tính lại từ `{source}`. Full recall (mọi điều nhãn) là số chính; core recall",
        "(chỉ điều vai `core` trong `eval/golden/article_roles_dev.jsonl`) là số bổ sung.",
        "",
        "| Nhóm | Câu tính điểm | " + " | ".join(f"full@{k} / core@{k}" for k in KS) + " |",
        "|---" * (len(KS) + 2) + "|",
    ]
    for score in scores:
        cells = " | ".join(f"{score.recall[k]:.3f} / {score.core_recall[k]:.3f}" for k in KS)
        lines.append(f"| {score.group} | {score.scored} | {cells} |")
    lines += [
        "",
        f"- Vai đã duyệt (`reviewed=true`), {len(reviewed)} câu: {', '.join(reviewed)}.",
        f"- Chưa duyệt, mọi điều nhãn mặc định `core`, {len(pending)} câu: {', '.join(pending)}.",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    report = Report.model_validate_json(args.report.read_text(encoding="utf-8"))
    questions = load_dev(GOLDEN_DIR)
    page = render(args.report.name, rescore(report, questions), questions)
    args.out.write_text(page, encoding="utf-8")


if __name__ == "__main__":
    main()
