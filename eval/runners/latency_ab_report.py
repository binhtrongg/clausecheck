"""Put the three graded runs of `latency_ab` side by side, against the criteria set before.

Only A1 and B are judged: A2 is there to show the run-to-run noise of time and tokens.
From apps/api (PYTHONPATH=.:../..), after `shipping_score` has judged A1 and B:
    uv run python -m eval.runners.latency_ab_report A1.json A2.json B.json
Writes dev-latency-ab-STAMP.md next to them. Calls nothing.
"""

import argparse
import logging
from collections.abc import Sequence
from pathlib import Path

from app.config import Settings
from eval.judge.identity import judge_identity
from eval.judge.runs import read_records
from eval.runners.judge_common import checked_dir
from eval.runners.latency_ab_metrics import Arm, mean, quantile, tokens
from eval.runners.oracle_score import score
from eval.runners.report import AnswerRecord, Report
from eval.runners.shipping_score import JUDGE_DIR, REPORTS

logger = logging.getLogger("eval.latency_ab_report")

SOFT_MARGIN = 0.03
# Asked for by name: the two that lost a cited article under a cap of two rounds.
WATCHED = ("q056", "q060")
# The dev set has no group for questions with several issues; this many expected articles.
MANY_ISSUES = 3


def _num(value: float | None, digits: int = 1) -> str:
    return "-" if value is None else f"{value:.{digits}f}"


def _lower(a1: float | None, a2: float | None, b: float | None) -> str:
    """Lower than both baseline runs, by more than they differ from each other."""
    if a1 is None or a2 is None or b is None:
        return "không đủ số"
    gain, noise = (a1 + a2) / 2 - b, abs(a1 - a2)
    if abs(gain) <= noise:
        return f"chưa kết luận (chênh {gain:.2f}, nhiễu A-A {noise:.2f})"
    return "đạt" if gain > 0 else "KHÔNG đạt"


def criteria(a1: Arm, a2: Arm, b: Arm) -> list[str]:
    """The criteria as written in the PR before the runs. Quality is held to A1 alone."""
    base_soft, soft = a1.soft(), b.soft()
    new = sorted(b.violating() - a1.violating())
    enough_soft = base_soft is not None and soft is not None and soft >= base_soft - SOFT_MARGIN
    ok = b.behavior_ok() >= a1.behavior_ok()
    rows = [
        ("TTFT p50 giảm", _lower(a1.first_text(0.5), a2.first_text(0.5), b.first_text(0.5))),
        ("TTFT p95 giảm", _lower(a1.first_text(0.95), a2.first_text(0.95), b.first_text(0.95))),
        ("Input token/câu giảm", _lower(a1.input_tokens(), a2.input_tokens(), b.input_tokens())),
        (
            "Chi phí/1000 câu giảm",
            _lower(a1.usd_per_thousand(), a2.usd_per_thousand(), b.usd_per_thousand()),
        ),
        ("behavior_ok không giảm", "đạt" if ok else "KHÔNG đạt"),
        ("Điểm mềm >= A1 - 0.03", "đạt" if enough_soft else "KHÔNG đạt"),
        ("Không câu nào có vi phạm mới", "đạt" if not new else f"KHÔNG đạt: {', '.join(new)}"),
    ]
    return ["| Tiêu chí | Kết quả |", "|---|---|", *(f"| {k} | {v} |" for k, v in rows)]


def _summary(arms: Sequence[Arm]) -> list[str]:
    def row(label: str, values: Sequence[str]) -> str:
        return f"| {label} | {' | '.join(values)} |"

    def per_question(arm: Arm, index: int) -> str:
        return _num(mean(arm.values(lambda a: tokens(a)[index])), 0)

    return [
        row("Số đo", [a.name for a in arms]),
        "|---" * (len(arms) + 1) + "|",
        row("TTFT p50 (s)", [_num(a.first_text(0.5)) for a in arms]),
        row("TTFT p95 (s)", [_num(a.first_text(0.95)) for a in arms]),
        row(
            "Lời gọi planner/câu",
            [
                _num(mean(a.values(lambda x: x.search.planner_calls if x.search else 0)), 2)
                for a in arms
            ],
        ),
        row("Input token/câu", [per_question(a, 0) for a in arms]),
        row("Cached/câu", [per_question(a, 1) for a in arms]),
        row("Output token/câu", [per_question(a, 2) for a in arms]),
        row("Reasoning/câu (trong output)", [per_question(a, 3) for a in arms]),
        row("USD/1000 câu", [_num(a.usd_per_thousand(), 2) for a in arms]),
        row(
            "behavior_ok",
            [f"{a.behavior_ok()}/{len(a.scores)}" if a.scores else "-" for a in arms],
        ),
        row("Điểm mềm", [_num(a.soft(), 3) for a in arms]),
        row("Câu có vi phạm", [str(len(a.violating())) if a.scores else "-" for a in arms]),
        row("Điều kỳ vọng trong ngữ cảnh", [_num(a.coverage(cited=False), 3) for a in arms]),
        row("Điều kỳ vọng được trích", [_num(a.coverage(cited=True), 3) for a in arms]),
        row("Lý do dừng", [str(dict(a.stop_reasons())) for a in arms]),
        row("Gọi calc mà tín hiệu báo không", [str(a.calc_signal_misses()) for a in arms]),
    ]


def _cell(answer: AnswerRecord | None, arm: Arm, question: str) -> str:
    if answer is None:
        return "-"
    scored = arm.scores.get(question)
    graded = "-"
    if scored:
        graded = f"{scored.soft:.2f}{'' if scored.behavior_ok else ' behavior✗'}"
        graded += f" vi phạm {scored.violations}" if scored.violations else ""
    calls = answer.search.planner_calls if answer.search else 0
    return (
        f"{_num(answer.first_text_seconds)}s, {calls} vòng, "
        f"{tokens(answer)[0] / 1000:.1f}k, {graded}"
    )


def _paired(arms: Sequence[Arm]) -> list[str]:
    ids = [r.id for r, _ in arms[0].answers]
    lines = [
        "Mỗi ô: TTFT, số lời gọi planner, input token, điểm mềm.",
        "",
        f"| câu | {' | '.join(a.name for a in arms)} |",
        "|---" * (len(arms) + 1) + "|",
    ]
    for question in ids:
        mark = " (theo dõi)" if question in WATCHED else ""
        cells = [_cell(a.answer(question), a, question) for a in arms]
        lines.append(f"| {question}{mark} | {' | '.join(cells)} |")
    return lines


def _many_issues(arms: Sequence[Arm]) -> list[str]:
    ids = [r.id for r, _ in arms[0].answers if len(set(r.expected)) >= MANY_ISSUES]
    lines = [
        f"Câu có từ {MANY_ISSUES} điều kỳ vọng: {', '.join(ids) or '-'}.",
        "",
        "| nhánh | behavior_ok | điểm mềm | điều kỳ vọng được trích | TTFT p50 (s) |",
        "|---|---|---|---|---|",
    ]
    for arm in arms:
        part = arm.only(ids)
        ok = f"{part.behavior_ok()}/{len(part.scores)}" if part.scores else "-"
        lines.append(
            f"| {arm.name} | {ok} | {_num(part.soft(), 3)} | "
            f"{_num(part.coverage(cited=True), 3)} | {_num(part.first_text(0.5))} |"
        )
    return lines


def _segments(arm: Arm) -> dict[str, list[float]]:
    found: dict[str, list[float]] = {}
    for _, answer in arm.answers:
        for call in answer.calls:
            found.setdefault(f"LLM {call.step}", []).append(call.duration_ms)
            if call.first_token_ms is not None:
                found.setdefault(f"{call.step}: token đầu", []).append(call.first_token_ms)
            if call.first_text_ms is not None:
                found.setdefault(f"{call.step}: chữ đầu", []).append(call.first_text_ms)
        for tool in answer.tool_traces:
            if not tool.cached:
                found.setdefault(tool.kind, []).append(tool.duration_ms)
    return found


def _timing(arms: Sequence[Arm]) -> list[str]:
    segments = [_segments(a) for a in arms]
    names = sorted({name for found in segments for name in found})
    lines = [
        "p50 / p95 (ms), số lần trong ngoặc.",
        "",
        f"| đoạn | {' | '.join(a.name for a in arms)} |",
        "|---" * (len(arms) + 1) + "|",
    ]
    for name in names:
        cells = []
        for found in segments:
            values = found.get(name, [])
            p50, p95 = quantile(values, 0.5), quantile(values, 0.95)
            cells.append(f"{_num(p50, 0)} / {_num(p95, 0)} ({len(values)})")
        lines.append(f"| {name} | {' | '.join(cells)} |")
    return lines


def _repeats(arms: Sequence[Arm]) -> list[str]:
    lines = [
        "Bài nằm trong input của một lời gọi planner mà phần trước của chính input đó đã có, "
        "cộng trên mọi lời gọi. Số đo trên nội dung, không phụ thuộc cờ: ở nhánh bật cờ đây là "
        "phần đã được thay bằng dòng tham chiếu.",
        "",
        "| nhánh | trùng trong cùng vòng: lượt / ký tự | trùng giữa các vòng: lượt / ký tự |",
        "|---|---|---|",
    ]
    for arm in arms:
        found = [item for _, a in arm.answers for item in a.repeats]
        lines.append(
            f"| {arm.name} | {sum(r.same_round_articles for r in found)} / "
            f"{sum(r.same_round_chars for r in found)} | "
            f"{sum(r.earlier_rounds_articles for r in found)} / "
            f"{sum(r.earlier_rounds_chars for r in found)} |"
        )
    return lines


def _positions(arms: Sequence[Arm]) -> list[str]:
    """Whether going first cost an arm its share of the provider's prompt cache."""
    lines = ["| vị trí chạy | tỉ lệ input cached |", "|---|---|"]
    answers = [a for arm in arms for _, a in arm.answers]
    for position in (1, 2, 3):
        here = [tokens(a) for a in answers if a.arm_position == position]
        sent = sum(t[0] for t in here)
        share = sum(t[1] for t in here) / sent if sent else None
        lines.append(f"| {position} | {_num(share, 3)} |")
    return lines


def render(arms: Sequence[Arm]) -> str:
    a1, a2, b = arms
    config = b.report.config
    parts = [
        f"# So baseline với bundle token/latency, tập {config.split}",
        "",
        f"Git `{config.git_commit}`. Sinh `{config.generator_model}`, embedder "
        f"`{config.embedder_id}`, rerank `{config.reranker}`, prompt "
        f"`{config.prompt_version}`, judge `{config.judge}`.",
        "",
        "## Tiêu chí đặt trước",
        "",
        *criteria(a1, a2, b),
        "",
        "## Tổng",
        "",
        *_summary(arms),
        "",
        "## Từng câu",
        "",
        *_paired(arms),
        "",
        "## Nhóm nhiều vấn đề",
        "",
        *_many_issues(arms),
        "",
        "## Thời gian theo đoạn",
        "",
        *_timing(arms),
        "",
        "## Bài gửi trùng",
        "",
        *_repeats(arms),
        "",
        "## Cache theo vị trí chạy",
        "",
        *_positions(arms),
        "",
    ]
    return "\n".join(parts)


def load(name: str, arm: str, *, judged: bool) -> Arm:
    report = Report.model_validate_json((REPORTS / name).read_text(encoding="utf-8"))
    if not judged:
        return Arm(arm, report, {}, {})
    judge = judge_identity(Settings())
    directory, _ = checked_dir(JUDGE_DIR, judge, [report], allow=False)
    records = read_records(directory / name.replace(".json", ".jsonl"))
    if not records:
        raise SystemExit(f"{name} has no judge records: run shipping_score first")
    report.config.judge = judge.id
    scores = score(name, records)
    return Arm(arm, report, scores, {r.question_id: r for r in records})


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", nargs=3, help="A1, A2 and B report files")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    names = [Path(name).name for name in args.reports]
    arms = [
        load(name, arm, judged=arm != "A2")
        for name, arm in zip(names, ("A1", "A2", "B"), strict=True)
    ]
    target = REPORTS / f"dev-latency-ab-{arms[-1].report.started_at:%Y%m%dT%H%M%SZ}.md"
    target.write_text(render(arms), encoding="utf-8")
    logger.info("wrote %s", target.name)


if __name__ == "__main__":
    main()
