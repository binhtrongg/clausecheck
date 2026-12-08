"""Compare retrieval-only runs with the dense baseline: recall, per-question change, misses.

From apps/api (PYTHONPATH=.:../..):
    uv run python -m eval.runners.retrieval_compare OUT BASE CANDIDATE...
"""

import argparse
from collections.abc import Sequence
from pathlib import Path

from eval.metrics.compare import compare
from eval.metrics.retrieval import recall_at_k
from eval.runners.compare import KS, rankings
from eval.runners.report import Report

# Set before the hybrid runs were looked at: when is a recall gain worth grading answers for.
CLEAR_GAIN_K = 5
CLEAR_GAIN = 0.05


def name_of(report: Report) -> str:
    config = report.config
    if config.retrieval_mode == "dense":
        return "dense"
    return f"{config.retrieval_mode}-{config.sparse_tokenizer}"


def clear_gain(baseline: Report, candidate: Report) -> bool:
    before = baseline.summary[-1].recall[CLEAR_GAIN_K]
    gain = candidate.summary[-1].recall[CLEAR_GAIN_K] - before
    change = compare(rankings(baseline), rankings(candidate), CLEAR_GAIN_K)
    return gain >= CLEAR_GAIN and len(change.better) > len(change.worse)


def _recall_table(reports: Sequence[Report]) -> list[str]:
    lines = ["## Recall full / core", "", "| Cấu hình | Nhóm | " + " | ".join(map(str, KS)) + " |"]
    lines.append("|---" * (len(KS) + 2) + "|")
    for report in reports:
        for score in report.summary:
            cells = [f"{score.recall[k]:.3f} / {score.core_recall[k]:.3f}" for k in KS]
            lines.append(f"| {name_of(report)} | {score.group} | " + " | ".join(cells) + " |")
    return [*lines, ""]


def _changes(baseline: Report, candidate: Report) -> list[str]:
    lines = [f"## {name_of(candidate)} so với dense", ""]
    lines += ["| k | Tốt lên | Giữ nguyên | Tệ đi |", "|---|---|---|---|"]
    for k in KS:
        change = compare(rankings(baseline), rankings(candidate), k)
        better = f"{len(change.better)}: {', '.join(change.better)}"
        worse = f"{len(change.worse)}: {', '.join(change.worse)}"
        lines.append(f"| {k} | {better} | {len(change.same)} | {worse} |")
    verdict = "có" if clear_gain(baseline, candidate) else "không"
    return [*lines, "", f"Tăng rõ theo tiêu chí đặt trước: **{verdict}**.", ""]


def _misses(reports: Sequence[Report], k: int) -> list[str]:
    """Labelled articles outside the top k, per question and configuration (* marks core)."""
    lines = [f"## Điều nhãn còn hụt ở top {k} (* = điều chính)", ""]
    lines += ["| Câu | " + " | ".join(map(name_of, reports)) + " |"]
    lines.append("|---" * (len(reports) + 1) + "|")
    for index, base in enumerate(reports[0].results):
        cells = []
        for report in reports:
            result = report.results[index]
            if recall_at_k(result.expected, result.ranked, k) is None:
                break
            missing = sorted(set(result.expected) - set(result.ranked[:k]))
            cells.append(", ".join(f"{no}{'*' if no in result.core else ''}" for no in missing))
        if any(cells):
            lines.append(f"| {base.id} | " + " | ".join(c or "—" for c in cells) + " |")
    return [*lines, ""]


def render(baseline: Report, candidates: Sequence[Report]) -> str:
    reports = [baseline, *candidates]
    lines = ["# BM25 và hybrid trên tập dev", ""] + _recall_table(reports)
    for candidate in candidates:
        lines += _changes(baseline, candidate)
    return "\n".join(lines + _misses(reports, 5) + _misses(reports, 50))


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
    page = render(reports[0], reports[1:])
    args.out.write_text(page, encoding="utf-8")
    print(page)


if __name__ == "__main__":
    main()
