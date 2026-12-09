"""Overtime and night-work pay, Điều 98 of the consolidated Labour Code."""

from dataclasses import dataclass
from enum import StrEnum
from fractions import Fraction

from agent.calc.result import CalcResult, format_number, format_vnd, round_half_up

# Điều 98.1: the minimum rate of the hourly wage, by kind of day.
NIGHT_SURCHARGE = Fraction(30, 100)  # Điều 98.2: "ít nhất bằng 30%"
NIGHT_OVERTIME_EXTRA = Fraction(20, 100)  # Điều 98.3: "thêm 20%"

# The 20% of Điều 98.3 is worded loosely. Taking it on the overtime rate of the day (150%,
# 200% or 300%) gives the widely quoted 210% / 270% / 390% for night overtime. That reading
# comes from the Government's decree, not from the corpus. [kiểm tra] before relying.
NIGHT_RATE_NOTE = (
    "Giờ làm thêm ban đêm: ngoài mức làm thêm giờ còn trả thêm 30% (Điều 98.2) và 20% tính "
    "theo mức làm thêm của loại ngày đó (Điều 98.3; cách tính 20% theo hướng dẫn của Chính "
    "phủ, chưa đối chiếu)."
)
HOLIDAY_NOTE = (
    "Ngày nghỉ lễ, tết: mức 300% chưa kể tiền lương ngày lễ, tết đối với người hưởng lương "
    "ngày (Điều 98.1.c)."
)
MINIMUM_NOTE = "Các mức là mức tối thiểu theo luật; hai bên có thể thỏa thuận cao hơn."
HOURLY_RATE_NOTE = (
    "Lương giờ lấy theo số liệu người dùng cung cấp; cách quy đổi lương tháng ra lương giờ "
    "do Chính phủ quy định, chưa đối chiếu."
)


class DayType(StrEnum):
    WEEKDAY = "ngay_thuong"
    WEEKLY_REST = "ngay_nghi_hang_tuan"
    HOLIDAY = "ngay_le_tet"


RATE_BY_DAY = {
    DayType.WEEKDAY: Fraction(150, 100),  # Điều 98.1.a
    DayType.WEEKLY_REST: Fraction(200, 100),  # Điều 98.1.b
    DayType.HOLIDAY: Fraction(300, 100),  # Điều 98.1.c
}
CLAUSE_BY_DAY = {DayType.WEEKDAY: "a", DayType.WEEKLY_REST: "b", DayType.HOLIDAY: "c"}


@dataclass(frozen=True)
class OvertimeInput:
    day_type: DayType
    overtime_hours: Fraction
    hourly_wage_vnd: Fraction
    # Part of `overtime_hours` worked at night.
    night_hours: Fraction = Fraction(0)


def _percent(rate: Fraction) -> str:
    return f"{format_number(rate * 100)}%"


def calc_overtime(data: OvertimeInput) -> CalcResult:
    tier = RATE_BY_DAY[data.day_type]
    day_hours = data.overtime_hours - data.night_hours
    night_rate = tier + NIGHT_SURCHARGE + NIGHT_OVERTIME_EXTRA * tier
    pay = data.hourly_wage_vnd * (day_hours * tier + data.night_hours * night_rate)
    steps = [
        f"Lương giờ = {format_vnd(round_half_up(data.hourly_wage_vnd))}.",
        f"{format_number(day_hours)} giờ làm thêm ban ngày x {_percent(tier)} "
        f"(Điều 98.1.{CLAUSE_BY_DAY[data.day_type]}).",
    ]
    notes = [MINIMUM_NOTE, HOURLY_RATE_NOTE]
    if data.night_hours:
        steps.append(
            f"{format_number(data.night_hours)} giờ làm thêm ban đêm x {_percent(night_rate)}."
        )
        notes.append(NIGHT_RATE_NOTE)
    if data.day_type is DayType.HOLIDAY:
        notes.append(HOLIDAY_NOTE)
    return CalcResult(
        steps=tuple(steps),
        conclusion=f"tiền lương làm thêm giờ tối thiểu = {format_vnd(round_half_up(pay))}",
        articles=(98,),
        notes=tuple(notes),
    )
