"""Compare the owner's hand grades with the judge's, and list every disagreement."""

from collections.abc import Mapping, Sequence

from eval.judge.agreement import Agreement, agreement
from eval.judge.grades import HumanGrade, overall_of, soft_score
from eval.judge.runs import CATEGORIES, JudgeRecord, labels_of
from ports.judge import JudgeCase

SUGGESTED_RAW = 0.85
SUGGESTED_KAPPA = 0.6
SUGGESTED_SOFT_GAP = 0.1


def _human_labels(grade: HumanGrade, banned: int) -> dict[str, list[str]]:
    broken = set(grade.must_not_say_violations or [])
    points = [p.verdict for p in sorted(grade.key_points, key=lambda p: p.index)]
    return {
        "behavior_ok": [str(grade.behavior_ok)],
        "key_points": [str(v) for v in points],
        "key_points_2": ["covered" if v == "covered" else "not" for v in points],
        "violations": [str(i in broken) for i in range(1, banned + 1)],
        "citations_ok": [str(grade.citations_ok)],
        "overall": [str(grade.overall)],
    }


def scores(
    grades: Sequence[HumanGrade],
    records: Mapping[str, JudgeRecord],
    cases: Mapping[str, JudgeCase],
) -> dict[str, Agreement]:
    human: dict[str, list[str]] = {name: [] for name in CATEGORIES}
    judge: dict[str, list[str]] = {name: [] for name in CATEGORIES}
    for grade in grades:
        banned = len(cases[grade.question_id].must_not_say)
        for name in CATEGORIES:
            human[name] += _human_labels(grade, banned)[name]
            judge[name] += labels_of(records[grade.question_id], banned)[name]
    return {name: agreement(human[name], judge[name]) for name in CATEGORIES if human[name]}


def disagreements(grade: HumanGrade, record: JudgeRecord, case: JudgeCase) -> list[str]:
    judged, lines, qid = record.judgement, [], grade.question_id

    def add(what: str, mine: object, theirs: object, reason: str) -> None:
        if mine != theirs:
            lines.append(f"- {qid}, {what}: bạn `{mine}`, judge `{theirs}`. Judge: {reason}")

    add("behavior_ok", grade.behavior_ok, judged.behavior_ok, judged.behavior_reason)
    verdicts = {p.index: p for p in judged.key_points}
    for point in grade.key_points:
        other = verdicts[point.index]
        add(f"ý {point.index} ({point.text})", point.verdict, other.verdict, other.evidence or "—")
    reasons = {v.index: v.reason for v in judged.violations}
    for index in range(1, len(case.must_not_say) + 1):
        mine = index in (grade.must_not_say_violations or [])
        add(f"vi phạm {index}", mine, index in reasons, reasons.get(index, "—"))
    add("citations_ok", grade.citations_ok, judged.citations_ok, judged.citations_reason)
    add("overall", grade.overall, record.overall, "tính theo quy tắc từ các mục trên")
    return lines


def inconsistent_overall(grade: HumanGrade) -> bool:
    """Whether the hand-written overall differs from the rule applied to the hand grades."""
    points = [(p.required, p.verdict) for p in grade.key_points if p.verdict is not None]
    if grade.behavior_ok is None or grade.overall is None:
        return False
    expected = overall_of(grade.behavior_ok, points, grade.must_not_say_violations or [])
    return expected != grade.overall


def _agreement_rows(
    grades: Sequence[HumanGrade],
    records: Mapping[str, JudgeRecord],
    cases: Mapping[str, JudgeCase],
) -> list[str]:
    lines = ["| Loại | Số mục | Đồng ý | Đồng ý thô | Kappa |", "|---|---|---|---|---|"]
    mine = {str(g.citations_ok) for g in grades}
    theirs = {str(records[g.question_id].judgement.citations_ok) for g in grades}
    for name, score in scores(grades, records, cases).items():
        kappa = "không xác định" if score.kappa is None else f"{score.kappa:.2f}"
        if name == "citations_ok" and (len(mine) < 2 or len(theirs) < 2):
            kappa = "không tính (một phía chỉ có một giá trị)"
        label = "overall (số phụ)" if name == "overall" else name
        agreed = round(score.raw * score.items)
        lines.append(f"| {label} | {score.items} | {agreed} | {score.raw:.2f} | {kappa} |")
    return [*lines, ""]


def _soft_rows(grades: Sequence[HumanGrade], records: Mapping[str, JudgeRecord]) -> list[str]:
    lines = ["Điểm mềm trên ý required (covered 1, partial 0,5, missing 0):", ""]
    lines += ["| Câu | Chấm tay | Judge |", "|---|---|---|"]
    pairs: list[tuple[float, float]] = []
    for grade in grades:
        required = {p.index: p.required for p in grade.key_points}
        mine = soft_score([(p.required, p.verdict) for p in grade.key_points if p.verdict])
        judged = records[grade.question_id].judgement.key_points
        theirs = soft_score([(required[p.index], p.verdict) for p in judged])
        if mine is not None and theirs is not None:
            pairs.append((mine, theirs))
            lines.append(f"| {grade.question_id} | {mine:.2f} | {theirs:.2f} |")
    if pairs:
        mean_mine = sum(a for a, _ in pairs) / len(pairs)
        mean_theirs = sum(b for _, b in pairs) / len(pairs)
        gap = sum(abs(a - b) for a, b in pairs) / len(pairs)
        lines.append(f"| **trung bình** | {mean_mine:.2f} | {mean_theirs:.2f} |")
        lines += ["", f"Chênh lệch tuyệt đối trung bình mỗi câu: {gap:.2f}."]
    return [*lines, ""]


def render(
    grades: Sequence[HumanGrade],
    records: Sequence[JudgeRecord],
    cases: Mapping[str, JudgeCase],
) -> str:
    judges = ", ".join(sorted({f"{r.provider}/{r.model}" for r in records}))
    lines = [f"Judge: `{judges}`", "", "# So sánh chấm tay và judge", ""]
    for pass_no in sorted({r.pass_no for r in records}):
        by_id = {r.question_id: r for r in records if r.pass_no == pass_no}
        if missing := [g.question_id for g in grades if g.question_id not in by_id]:
            raise ValueError(f"judge pass {pass_no} lacks {missing}; run run-judge again")
        lines += [f"## Lượt judge {pass_no}", ""]
        lines += _agreement_rows(grades, by_id, cases) + _soft_rows(grades, by_id)
        invalid = sum(p.evidence_invalid for r in by_id.values() for p in r.judgement.key_points)
        lines += [f"Verdict bị hạ vì dẫn chứng không hợp lệ: {invalid}.", ""]
    first = {r.question_id: r for r in records if r.pass_no == 1}
    found = [
        line
        for grade in grades
        for line in disagreements(grade, first[grade.question_id], cases[grade.question_id])
    ]
    lines += ["## Bất đồng (lượt 1)", "", *(found or ["Không có."]), ""]
    if odd := [g.question_id for g in grades if inconsistent_overall(g)]:
        lines += [f"**overall bạn ghi lệch quy tắc ở:** {', '.join(odd)}", ""]
    lines += [
        "## Gợi ý (bạn quyết)",
        "",
        "Số chính: behavior_ok, must_not_say và điểm mềm. Có thể dùng judge nếu behavior_ok "
        f"đồng ý ≥ {SUGGESTED_RAW:.2f} (kappa ≥ {SUGGESTED_KAPPA:.1f}) và chênh lệch điểm mềm "
        f"trung bình ≤ {SUGGESTED_SOFT_GAP:.2f}. Với {len(grades)} câu, một câu lệch đã là "
        f"{1 / len(grades):.0%}, nên đây chỉ là kiểm tra sơ bộ.",
        "",
    ]
    return "\n".join(lines)
