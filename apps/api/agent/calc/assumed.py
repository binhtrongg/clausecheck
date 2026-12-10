"""The calculators of `calc_assumptions`: a value the model left out gets its default here, and
every such value is reported with where it came from."""

from collections.abc import Sequence
from dataclasses import replace
from decimal import Decimal
from typing import ClassVar, Self

from pydantic import Field, model_validator

from agent.calc import assumptions as said_by
from agent.calc.arguments import CalcArgs, LeaveArgs, OvertimeArgs, SeveranceArgs
from agent.calc.assumptions import Assumption, Source, source_of
from agent.calc.overtime import HOURLY_RATE_NOTE
from agent.calc.result import CalcResult
from agent.calc.severance import MIN_MONTHS_FOR_ALLOWANCE, MONTHS_PER_YEAR, PartialYearRule

# 26 days of 8 hours: a common convention, not checked against any legal text. [kiểm tra]
DEFAULT_MONTHLY_HOURS = Decimal(208)
ONLY_IF_SAID = "Chỉ điền khi người dùng đã nêu, nếu không thì bỏ trống."
WAGE_NOTE = "Cách quy đổi lương tháng ra lương giờ do Chính phủ quy định, chưa đối chiếu."


class AssumedSeveranceArgs(SeveranceArgs):
    description: ClassVar[str] = f"{SeveranceArgs.description} Tham số tùy chọn: {ONLY_IF_SAID}"

    months_unemployment_insurance: int = Field(
        default=0, ge=0, description=f"Số tháng đã tham gia bảo hiểm thất nghiệp. {ONLY_IF_SAID}"
    )
    months_already_paid: int = Field(
        default=0, ge=0, description=f"Số tháng đã được chi trả trợ cấp. {ONLY_IF_SAID}"
    )
    partial_year_rule: PartialYearRule = Field(
        default=PartialYearRule.DECREE,
        description=f"decree: làm tròn tháng lẻ; exact: đúng tỷ lệ. {ONLY_IF_SAID}",
    )

    def calculate_for(self, user_texts: Sequence[str]) -> CalcResult:
        result = self.calculate()
        # Below the minimum nothing is paid, whatever is deducted or rounded.
        if self.months_worked < MIN_MONTHS_FOR_ALLOWANCE:
            return result
        text = said_by.said(user_texts)
        found = [
            Assumption(
                "months_unemployment_insurance",
                str(self.months_unemployment_insurance),
                "mặc định là chưa đóng bảo hiểm thất nghiệp; đã đóng thì số tiền thấp hơn",
                source_of(
                    filled="months_unemployment_insurance" in self.model_fields_set,
                    stated=said_by.states_insurance_months(
                        text, self.months_unemployment_insurance
                    ),
                    is_default=self.months_unemployment_insurance == 0,
                ),
            ),
            Assumption(
                "months_already_paid",
                str(self.months_already_paid),
                "mặc định là chưa được chi trả trợ cấp lần nào",
                source_of(
                    filled="months_already_paid" in self.model_fields_set,
                    stated=said_by.states_paid_months(text, self.months_already_paid),
                    is_default=self.months_already_paid == 0,
                ),
            ),
        ]
        counted = self.months_worked - self.months_unemployment_insurance - self.months_already_paid
        if counted % MONTHS_PER_YEAR:
            found.append(self._rounding(text))
        return replace(result, assumptions=tuple(found))

    def _rounding(self, text: str) -> Assumption:
        exact = self.partial_year_rule is PartialYearRule.EXACT
        return Assumption(
            "partial_year_rule",
            self.partial_year_rule.value,
            "mặc định làm tròn tháng lẻ theo hướng dẫn của Chính phủ, chưa đối chiếu",
            source_of(
                filled="partial_year_rule" in self.model_fields_set,
                stated=exact and said_by.states_exact_rounding(text),
                is_default=not exact,
            ),
        )


class AssumedOvertimeArgs(OvertimeArgs):
    description: ClassVar[str] = (
        "Tính tiền lương làm thêm giờ tối thiểu (Điều 98). Cần lương giờ hoặc lương tháng; "
        f"không gọi khi thiếu cả hai. Số giờ làm việc tiêu chuẩn mỗi tháng: {ONLY_IF_SAID}"
    )

    night_hours: Decimal = Field(
        default=Decimal(0),
        ge=0,
        description=f"Trong số đó, số giờ làm thêm ban đêm. {ONLY_IF_SAID}",
    )
    hourly_wage_vnd: int | None = Field(
        default=None, gt=0, description=f"Lương một giờ, đồng. {ONLY_IF_SAID} Không tự quy đổi."
    )
    monthly_working_hours: Decimal | None = Field(
        default=None, gt=0, description=f"Số giờ làm việc bình thường trong tháng. {ONLY_IF_SAID}"
    )

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.night_hours > self.overtime_hours:
            raise ValueError("night hours exceed overtime hours")
        if self.hourly_wage_vnd is None and self.monthly_salary_vnd is None:
            raise ValueError("an hourly wage or a monthly salary is required")
        return self

    def calculate_for(self, user_texts: Sequence[str]) -> CalcResult:
        text = said_by.said(user_texts)
        filled = self.model_copy()
        if filled.monthly_working_hours is None:
            filled.monthly_working_hours = DEFAULT_MONTHLY_HOURS
        result = filled.calculate()
        # The wage's origin is in the assumptions; the old note claimed it was the user's.
        notes = tuple(WAGE_NOTE if n == HOURLY_RATE_NOTE else n for n in result.notes)
        found = [self._wage(text, filled.monthly_working_hours), self._night(text)]
        return replace(result, notes=notes, assumptions=tuple(a for a in found if a))

    def _wage(self, text: str, hours: Decimal) -> Assumption | None:
        if self.hourly_wage_vnd is not None:
            if said_by.states_amount(text, self.hourly_wage_vnd):
                return None
            value = str(self.hourly_wage_vnd)
            return Assumption(
                "hourly_wage_vnd", value, "người dùng không nêu lương giờ này", Source.MODEL
            )
        return Assumption(
            "monthly_working_hours",
            str(hours),
            "mặc định 26 ngày x 8 giờ; công ty quy đổi khác thì số tiền thay đổi",
            source_of(
                filled=self.monthly_working_hours is not None,
                stated=said_by.states_working_hours(text, hours),
                is_default=hours == DEFAULT_MONTHLY_HOURS,
            ),
        )

    def _night(self, text: str) -> Assumption:
        return Assumption(
            "night_hours",
            str(self.night_hours),
            "mặc định không có giờ làm thêm ban đêm",
            source_of(
                filled="night_hours" in self.model_fields_set,
                stated=said_by.states_night_hours(text, self.night_hours),
                is_default=self.night_hours == 0,
            ),
        )


class AssumedLeaveArgs(LeaveArgs):
    description: ClassVar[str] = f"{LeaveArgs.description} Tham số tùy chọn: {ONLY_IF_SAID}"

    days_taken: Decimal = Field(
        default=Decimal(0), ge=0, description=f"Số ngày đã nghỉ. {ONLY_IF_SAID}"
    )

    def calculate_for(self, user_texts: Sequence[str]) -> CalcResult:
        taken = Assumption(
            "days_taken",
            str(self.days_taken),
            "mặc định chưa nghỉ ngày nào",
            source_of(
                filled="days_taken" in self.model_fields_set,
                stated=said_by.states_days_taken(said_by.said(user_texts), self.days_taken),
                is_default=self.days_taken == 0,
            ),
        )
        return replace(self.calculate(), assumptions=(taken,))


ASSUMED_MODELS: tuple[type[CalcArgs], ...] = (
    AssumedSeveranceArgs,
    AssumedOvertimeArgs,
    AssumedLeaveArgs,
)
