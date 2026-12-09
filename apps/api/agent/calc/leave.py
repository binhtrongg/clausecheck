"""Annual leave, Điều 113 and Điều 114 of the consolidated Labour Code."""

from dataclasses import dataclass
from enum import StrEnum
from fractions import Fraction

from agent.calc.result import CalcResult, format_number

FULL_YEAR_MONTHS = 12  # Điều 113.1: leave starts after 12 months, before that Điều 113.2
SENIORITY_STEP_MONTHS = 60  # Điều 114: one extra day per full 5 years with the same employer
PRORATA_NOTE = (
    "Chưa đủ 12 tháng: số ngày theo tỷ lệ với số tháng làm việc (Điều 113.2). Cách làm tròn "
    "số ngày lẻ do Chính phủ quy định, chưa đối chiếu."
)


class WorkCondition(StrEnum):
    NORMAL = "binh_thuong"  # Điều 113.1.a
    HEAVY = "nang_nhoc"  # Điều 113.1.b: heavy, hazardous, minors, disabled
    EXTRA_HEAVY = "dac_biet_nang_nhoc"  # Điều 113.1.c


BASE_DAYS = {
    WorkCondition.NORMAL: 12,
    WorkCondition.HEAVY: 14,
    WorkCondition.EXTRA_HEAVY: 16,
}
CLAUSE_BY_CONDITION = {
    WorkCondition.NORMAL: "a",
    WorkCondition.HEAVY: "b",
    WorkCondition.EXTRA_HEAVY: "c",
}


@dataclass(frozen=True)
class LeaveInput:
    condition: WorkCondition
    # Months worked for the same employer.
    months_worked: int
    days_taken: Fraction = Fraction(0)


def calc_leave(data: LeaveInput) -> CalcResult:
    base = BASE_DAYS[data.condition]
    clause = CLAUSE_BY_CONDITION[data.condition]
    steps = [
        f"Số ngày nghỉ hằng năm cơ bản = {base} ngày làm việc (Điều 113.1.{clause}).",
    ]
    notes: tuple[str, ...] = ()
    articles: tuple[int, ...]
    if data.months_worked < FULL_YEAR_MONTHS:
        days = Fraction(base * data.months_worked, FULL_YEAR_MONTHS)
        steps.append(f"{data.months_worked} tháng làm việc: {base} x {data.months_worked}/12.")
        notes = (PRORATA_NOTE,)
        articles = (113,)
    else:
        extra = data.months_worked // SENIORITY_STEP_MONTHS
        days = Fraction(base + extra)
        steps.append(
            f"Làm việc {data.months_worked} tháng cho cùng một người sử dụng lao động: "
            f"tăng thêm {extra} ngày (cứ đủ 05 năm tăng 01 ngày, Điều 114)."
        )
        articles = (113, 114)
    conclusion = f"{format_number(days)} ngày nghỉ hằng năm"
    if data.days_taken:
        remaining = max(days - data.days_taken, Fraction(0))
        conclusion += f"; đã nghỉ {format_number(data.days_taken)}, còn {format_number(remaining)}"
    return CalcResult(tuple(steps), conclusion, articles, notes)
