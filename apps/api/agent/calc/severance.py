"""Severance (Điều 46) and job-loss allowance (Điều 47) of the consolidated Labour Code."""

from dataclasses import dataclass
from enum import StrEnum
from fractions import Fraction

from agent.calc.result import CalcResult, format_number, format_vnd, round_half_up

MIN_MONTHS_FOR_ALLOWANCE = 12  # Điều 46.1 and 47.1: "từ đủ 12 tháng trở lên"
MONTHS_PER_YEAR = 12
HALF_YEAR_MONTHS = 6
SEVERANCE_MONTHS_PER_YEAR = Fraction(1, 2)  # Điều 46.1: "một nửa tháng tiền lương"
JOB_LOSS_MONTHS_PER_YEAR = Fraction(1)  # Điều 47.1: "01 tháng tiền lương"
JOB_LOSS_MIN_MONTHS = Fraction(2)  # Điều 47.1: "ít nhất bằng 02 tháng tiền lương"

# Điều 46.2 leaves the treatment of odd months to the Government's decree, which is not in the
# corpus. The decree's rule (up to 6 odd months count as half a year, more than 6 as a full
# year) is recalled, not verified. [kiểm tra] against Nghị định 145/2020/NĐ-CP before relying.
DECREE_ROUNDING_NOTE = (
    "Tháng lẻ tính theo hướng dẫn của Chính phủ: đến 6 tháng là nửa năm, trên 6 tháng là một "
    "năm (nghị định hướng dẫn nằm ngoài kho luật, chưa đối chiếu)."
)
EXACT_ROUNDING_NOTE = "Tháng lẻ tính đúng theo tỷ lệ, không làm tròn."
EXCLUSIONS_NOTE = (
    "Không áp dụng nếu người lao động đủ điều kiện hưởng lương hưu hoặc chấm dứt hợp đồng "
    "thuộc điểm e khoản 1 Điều 36 (Điều 46.1)."
)


class SeveranceKind(StrEnum):
    RESIGNATION = "thoi_viec"  # Điều 46
    JOB_LOSS = "mat_viec"  # Điều 47


class PartialYearRule(StrEnum):
    DECREE = "decree"
    EXACT = "exact"


@dataclass(frozen=True)
class SeveranceInput:
    kind: SeveranceKind
    months_worked: int
    average_salary_vnd: int
    # Điều 46.2 and 47.2: time under unemployment insurance and time already paid out.
    months_unemployment_insurance: int = 0
    months_already_paid: int = 0
    partial_year_rule: PartialYearRule = PartialYearRule.DECREE


def years_of_service(months: int, rule: PartialYearRule) -> Fraction:
    if rule is PartialYearRule.EXACT:
        return Fraction(months, MONTHS_PER_YEAR)
    whole, odd = divmod(months, MONTHS_PER_YEAR)
    if odd == 0:
        return Fraction(whole)
    return Fraction(whole) + (Fraction(1, 2) if odd <= HALF_YEAR_MONTHS else Fraction(1))


def calc_severance(data: SeveranceInput) -> CalcResult:
    article = 46 if data.kind is SeveranceKind.RESIGNATION else 47
    if data.months_worked < MIN_MONTHS_FOR_ALLOWANCE:
        return CalcResult(
            steps=(
                f"Thời gian làm việc {data.months_worked} tháng, dưới 12 tháng (Điều {article}.1).",
            ),
            conclusion="chưa đủ điều kiện, trợ cấp bằng 0 đồng",
            articles=(article,),
        )
    counted = max(
        0, data.months_worked - data.months_unemployment_insurance - data.months_already_paid
    )
    years = years_of_service(counted, data.partial_year_rule)
    months_of_pay = _months_of_pay(data.kind, years)
    amount = round_half_up(months_of_pay * data.average_salary_vnd)
    steps = (
        f"Thời gian tính trợ cấp = {data.months_worked} - {data.months_unemployment_insurance} "
        f"(bảo hiểm thất nghiệp) - {data.months_already_paid} (đã được chi trả) = {counted} tháng, "
        f"tính là {format_number(years)} năm (Điều {article}.2).",
        f"Số tháng lương được trả = {format_number(months_of_pay)} (Điều {article}.1).",
        f"Tiền lương bình quân 6 tháng liền kề = {format_vnd(data.average_salary_vnd)} "
        f"(Điều {article}.3).",
    )
    rounding = (
        EXACT_ROUNDING_NOTE
        if data.partial_year_rule is PartialYearRule.EXACT
        else DECREE_ROUNDING_NOTE
    )
    return CalcResult(
        steps=steps,
        conclusion=f"{format_number(months_of_pay)} tháng lương = {format_vnd(amount)}",
        articles=(article,),
        notes=(rounding, EXCLUSIONS_NOTE) if article == 46 else (rounding,),
    )


def _months_of_pay(kind: SeveranceKind, years: Fraction) -> Fraction:
    if kind is SeveranceKind.RESIGNATION:
        return years * SEVERANCE_MONTHS_PER_YEAR
    return max(years * JOB_LOSS_MONTHS_PER_YEAR, JOB_LOSS_MIN_MONTHS)
