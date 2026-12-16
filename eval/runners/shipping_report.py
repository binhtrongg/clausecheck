"""Numbers of a shipping run and its judgements, as a Markdown page.

Only counts and scores are written; the report says what happened, not what to change.
"""

import statistics
from collections.abc import Sequence
from dataclasses import dataclass

from eval.judge.runs import JudgeRecord
from eval.metrics.group_b import GroupBCheck
from eval.runners.oracle_score import Scored
from eval.runners.report import AnswerRecord, QuestionResult, Report, SearchRecord

GROUPS = ("A", "B", "C", "D", "E")
TOOL_LIMIT = "tool_limit"
CALC_PREFIX = "calc_"


@dataclass(frozen=True)
class Judged:
    scores: dict[str, Scored]
    records: dict[str, JudgeRecord]
    group_b_checks: tuple[GroupBCheck, ...] = ()


def _mean(values: Sequence[float]) -> str:
    return f"{sum(values) / len(values):.3f}" if values else "-"


def _quantile(values: Sequence[float], share: float) -> str:
    if not values:
        return "-"
    ordered = sorted(values)
    return f"{ordered[min(len(ordered) - 1, round(share * (len(ordered) - 1)))]:.1f}"


def recall(result: QuestionResult, wanted: Sequence[int]) -> float | None:
    """Share of the wanted articles that were in the context the answer was written from."""
    if not wanted or result.answer is None:
        return None
    return len(set(wanted) & set(result.answer.context)) / len(set(wanted))


def calc_calls(answer: AnswerRecord) -> int:
    calls = answer.search.tool_calls if answer.search else []
    return sum(call.name.startswith(CALC_PREFIX) for call in calls)


def _group_rows(report: Report, judged: Judged) -> list[str]:
    rows = [
        "| nhóm | n | behavior_ok | điểm mềm | vi phạm | citations_ok | recall đủ | recall core |"
    ]
    rows.append("|---|---|---|---|---|---|---|---|")
    for group in GROUPS:
        members = [r for r in report.results if r.group == group and r.answer]
        scored = [judged.scores[r.id] for r in members if r.id in judged.scores]
        full = [v for r in members if (v := recall(r, r.expected)) is not None]
        core = [v for r in members if (v := recall(r, r.core)) is not None]
        rows.append(
            f"| {group} | {len(members)} | {sum(s.behavior_ok for s in scored)}/{len(scored)} "
            f"| {_mean([s.soft for s in scored])} | {sum(s.violations for s in scored)} "
            f"| {sum(s.citations_ok for s in scored)}/{len(scored)} "
            f"| {_mean(full)} | {_mean(core)} |"
        )
    return rows


def _search_capped(search: SearchRecord) -> bool:
    # Reports saved before the flag existed only have the stop reason.
    return search.search_limit_reached or search.stop_reason == TOOL_LIMIT


def _group_b_code(checks: Sequence[GroupBCheck]) -> list[str]:
    if not checks:
        return []
    numeric = [c for c in checks if c.kind == "numeric"]
    clarify = [c for c in checks if c.kind == "no_money_amount"]
    parts = [f"{c.question_id}={'ok' if c.passed else 'miss'}" for c in numeric]
    lines: list[str] = []
    if numeric:
        ok = sum(c.passed for c in numeric)
        lines.append(
            f"- Kiểm tra số liệu nhóm B bằng code (không đổi điểm mềm/overall): "
            f"{ok}/{len(numeric)} khớp đáp án chuẩn ({', '.join(parts)})."
        )
    if clarify:
        flagged = [c.question_id for c in clarify if not c.passed]
        lines.append(
            f"- Cờ tiền ở câu thiếu dữ kiện (clarify): {len(flagged)}/{len(clarify)}"
            + (f" ({', '.join(flagged)})" if flagged else "")
            + "."
        )
    return lines


def _tools(report: Report, group_b_checks: Sequence[GroupBCheck] = ()) -> list[str]:
    answers = [(r, r.answer) for r in report.results if r.answer]
    group_b = [(r, a) for r, a in answers if r.group == "B"]
    group_d = [(r, a) for r, a in answers if r.group == "D"]
    capped = [r.id for r, a in answers if a.search and _search_capped(a.search)]
    lines = [
        f"- Nhóm B: {sum(calc_calls(a) for _, a in group_b)} lần gọi công cụ tính, "
        f"{sum(calc_calls(a) > 0 for _, a in group_b)}/{len(group_b)} câu có gọi "
        f"({', '.join(f'{r.id}={calc_calls(a)}' for r, a in group_b)}).",
        *_group_b_code(group_b_checks),
        f"- Nhóm D dùng pending_amendments: {sum(bool(a.amendment_ids) for _, a in group_d)}"
        f"/{len(group_d)} câu ({', '.join(f'{r.id}={a.amendment_ids}' for r, a in group_d)}).",
        f"- Chạm trần {TOOL_LIMIT}: {len(capped)}/{len(answers)} câu {capped}.",
    ]
    return lines


def _cost_and_time(report: Report, estimated_usd: float | None) -> list[str]:
    answers = [a for r in report.results if (a := r.answer)]
    costs = [a.cost_usd or 0.0 for a in answers]
    first = [a.first_text_seconds for a in answers if a.first_text_seconds is not None]
    total = [a.seconds for a in answers if a.seconds is not None]
    lines = [
        f"- Chi phí thật (sinh câu trả lời): {sum(costs):.4f} USD, trung bình "
        f"{statistics.mean(costs) if costs else 0:.5f} USD/câu, "
        f"lớn nhất {max(costs, default=0):.5f}.",
    ]
    if estimated_usd is not None:
        lines.append(f"- Ước lượng trước khi chạy cho phần sinh: {estimated_usd:.4f} USD.")
    lines += [
        f"- Đến chữ đầu tiên (giây): p50 {_quantile(first, 0.5)}, p95 {_quantile(first, 0.95)}.",
        f"- Tổng thời gian một câu (giây): p50 {_quantile(total, 0.5)}, "
        f"p95 {_quantile(total, 0.95)}.",
        f"- Số lần gọi LLM mỗi câu: trung bình "
        f"{statistics.mean([a.llm_calls for a in answers]) if answers else 0:.2f}.",
    ]
    return lines


def _tokens(report: Report) -> list[str]:
    checks = [c for r in report.results if r.answer for c in r.answer.token_checks]
    if not checks:
        return ["- Không có lần gọi luồng nào có cả số ước lượng và số thật."]
    est_in = sum(c.estimated_input for c in checks)
    est_out = sum(c.estimated_output for c in checks)
    real_in = sum(c.counted_input for c in checks)
    real_out = sum(c.counted_output for c in checks)
    return [
        f"- {len(checks)} lần gọi luồng. Vào: ước lượng {est_in}, thật {real_in} "
        f"(thật/ước lượng {real_in / est_in:.2f}). Ra: ước lượng {est_out}, thật {real_out} "
        f"(thật/ước lượng {real_out / est_out:.2f})."
    ]


def _ranked_recall(result: QuestionResult, depth: int) -> float | None:
    """Share of the expected articles among the first `depth` of the dense ranking."""
    if not result.expected:
        return None
    return len(set(result.expected) & set(result.ranked[:depth])) / len(set(result.expected))


def _overall(report: Report, judged: Judged) -> list[str]:
    answered = [r for r in report.results if r.answer]
    scored = [judged.scores[r.id] for r in answered if r.id in judged.scores]
    passed = [
        r.id for r in answered if r.id in judged.records and judged.records[r.id].overall == "pass"
    ]
    depth = report.config.top_k
    at_k = [v for r in answered if (v := _ranked_recall(r, depth)) is not None]
    in_context = [v for r in answered if (v := recall(r, r.expected)) is not None]
    costs = sum(r.answer.cost_usd or 0.0 for r in answered if r.answer)
    capped = sum(
        1
        for r in answered
        if r.answer and r.answer.search and _search_capped(r.answer.search)
    )
    return [
        f"- Câu có câu trả lời: {len(answered)}/{len(report.results)}; được chấm: {len(scored)}.",
        f"- Điểm mềm: {_mean([s.soft for s in scored])}; behavior_ok: "
        f"{sum(s.behavior_ok for s in scored)}/{len(scored)}; "
        f"đạt tổng thể: {len(passed)}/{len(scored)}.",
        f"- Recall@{depth} của xếp hạng dense: {_mean(at_k)}; recall của ngữ cảnh đưa vào "
        f"câu trả lời: {_mean(in_context)} (câu có nhãn điều luật).",
        f"- Chi phí sinh mỗi 1000 câu: {costs / max(len(answered), 1) * 1000:.2f} USD; "
        f"câu chạm trần {TOOL_LIMIT}: {capped}/{len(answered)}.",
    ]


def render(report: Report, judged: Judged, estimated_usd: float | None, judge_usd: float) -> str:
    config = report.config
    unlawful_note = (
        "`refuse_unlawful` (q311, q312) chưa được người hiệu chỉnh; hai câu này chưa duyệt. "
        if config.split == "dev"
        else ""
    )
    parts = [
        f"Judge: `{config.judge}`",
        "",
        f"# Đo trên profile shipping, tập {config.split}",
        "",
        f"Git: `{config.git_commit}`, agent: {config.agent}.",
        "",
        f"Sinh: `{config.generator_model}`, embedder `{config.embedder_id}`, rerank "
        f"`{config.reranker}`, prompt `{config.prompt_version}`, streaming {config.streaming}. "
        f"Judge `{config.judge}`, chi phí chấm {judge_usd:.4f} USD.",
        "",
        "**Không so sánh trực tiếp với số đo trước PR 8** (đường không streaming, prompt "
        f"`answer-v1`). {unlawful_note}Chạy bằng `pipeline.run`, không qua lớp guard của chat.",
        "",
        "## Tổng",
        "",
        *_overall(report, judged),
        "",
        "## Theo nhóm",
        "",
        *_group_rows(report, judged),
        "",
        "## Công cụ",
        "",
        *_tools(report, judged.group_b_checks),
        "",
        "## Chi phí và độ trễ",
        "",
        *_cost_and_time(report, estimated_usd),
        "",
        "## Token: ước lượng so với số thật",
        "",
        *_tokens(report),
        "",
    ]
    return "\n".join(parts)
