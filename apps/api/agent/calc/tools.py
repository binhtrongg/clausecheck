"""The calculators as agent tools: arguments are validated at the boundary, then computed."""

from collections.abc import Callable
from decimal import Decimal
from fractions import Fraction
from typing import ClassVar, Self

from pydantic import BaseModel, Field, ValidationError, model_validator

from agent.calc.leave import LeaveInput, WorkCondition, calc_leave
from agent.calc.overtime import DayType, OvertimeInput, calc_overtime
from agent.calc.result import CalcResult
from agent.calc.severance import PartialYearRule, SeveranceInput, SeveranceKind, calc_severance
from agent.tools import ToolContext, ToolName, ToolRequest, ToolResult
from ports.llm_client import ToolSpec
from retrieval.search import RetrievedArticle

MAX_MONTHS = 1200
MAX_OVERTIME_HOURS = 24

ArticleLookup = Callable[[int], RetrievedArticle | None]


class CalcArgs(BaseModel):
    """Base of every calculator's arguments."""

    name: ClassVar[ToolName]
    description: ClassVar[str]
    label: ClassVar[str]

    def calculate(self) -> CalcResult:
        raise NotImplementedError


class SeveranceArgs(CalcArgs):
    name: ClassVar[ToolName] = "calc_severance"
    description: ClassVar[str] = (
        "Tính trợ cấp thôi việc (Điều 46) hoặc trợ cấp mất việc làm (Điều 47) từ số liệu "
        "người dùng đã nêu. Không gọi khi thiếu số tháng làm việc hoặc mức lương."
    )
    label: ClassVar[str] = "Đang tính trợ cấp"

    kind: SeveranceKind = Field(description="thoi_viec (Điều 46) hoặc mat_viec (Điều 47)")
    months_worked: int = Field(ge=0, le=MAX_MONTHS, description="Tổng số tháng làm việc thực tế")
    average_salary_vnd: int = Field(gt=0, description="Lương bình quân 6 tháng liền kề, đồng")
    months_unemployment_insurance: int = Field(
        default=0, ge=0, description="Số tháng đã tham gia bảo hiểm thất nghiệp"
    )
    months_already_paid: int = Field(
        default=0, ge=0, description="Số tháng đã được chi trả trợ cấp thôi việc hoặc mất việc"
    )
    partial_year_rule: PartialYearRule = Field(
        default=PartialYearRule.DECREE,
        description="decree: tháng lẻ đến 6 tháng là nửa năm, trên 6 tháng là một năm; "
        "exact: tính đúng theo tỷ lệ",
    )

    @model_validator(mode="after")
    def _deductions_fit(self) -> Self:
        if self.months_unemployment_insurance + self.months_already_paid > self.months_worked:
            raise ValueError("deducted months exceed the months worked")
        return self

    def calculate(self) -> CalcResult:
        return calc_severance(
            SeveranceInput(
                kind=self.kind,
                months_worked=self.months_worked,
                average_salary_vnd=self.average_salary_vnd,
                months_unemployment_insurance=self.months_unemployment_insurance,
                months_already_paid=self.months_already_paid,
                partial_year_rule=self.partial_year_rule,
            )
        )


class OvertimeArgs(CalcArgs):
    name: ClassVar[ToolName] = "calc_overtime"
    description: ClassVar[str] = (
        "Tính tiền lương làm thêm giờ tối thiểu (Điều 98). Cần lương giờ, hoặc lương tháng "
        "kèm số giờ làm việc tiêu chuẩn mỗi tháng. Không gọi khi thiếu."
    )
    label: ClassVar[str] = "Đang tính tiền làm thêm giờ"

    day_type: DayType = Field(
        description="ngay_thuong, ngay_nghi_hang_tuan hoặc ngay_le_tet (gồm ngày nghỉ có lương)"
    )
    overtime_hours: Decimal = Field(gt=0, le=MAX_OVERTIME_HOURS, description="Tổng giờ làm thêm")
    night_hours: Decimal = Field(
        default=Decimal(0), ge=0, description="Trong số đó, số giờ làm thêm vào ban đêm"
    )
    hourly_wage_vnd: int | None = Field(default=None, gt=0, description="Lương một giờ, đồng")
    monthly_salary_vnd: int | None = Field(default=None, gt=0, description="Lương tháng, đồng")
    monthly_working_hours: Decimal | None = Field(
        default=None, gt=0, description="Số giờ làm việc bình thường trong tháng"
    )

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.night_hours > self.overtime_hours:
            raise ValueError("night hours exceed overtime hours")
        has_monthly = self.monthly_salary_vnd is not None and self.monthly_working_hours
        if self.hourly_wage_vnd is None and not has_monthly:
            raise ValueError("an hourly wage, or a monthly salary with hours, is required")
        return self

    def _hourly_wage(self) -> Fraction:
        if self.hourly_wage_vnd is not None:
            return Fraction(self.hourly_wage_vnd)
        if self.monthly_salary_vnd is None or self.monthly_working_hours is None:
            raise ValueError("an hourly wage, or a monthly salary with hours, is required")
        return Fraction(self.monthly_salary_vnd) / Fraction(self.monthly_working_hours)

    def calculate(self) -> CalcResult:
        return calc_overtime(
            OvertimeInput(
                day_type=self.day_type,
                overtime_hours=Fraction(self.overtime_hours),
                hourly_wage_vnd=self._hourly_wage(),
                night_hours=Fraction(self.night_hours),
            )
        )


class LeaveArgs(CalcArgs):
    name: ClassVar[ToolName] = "calc_leave"
    description: ClassVar[str] = (
        "Tính số ngày nghỉ hằng năm (Điều 113, 114) theo điều kiện làm việc và thâm niên."
    )
    label: ClassVar[str] = "Đang tính ngày nghỉ phép"

    condition: WorkCondition = Field(
        description="binh_thuong (12 ngày), nang_nhoc (14 ngày: nặng nhọc, độc hại, nguy hiểm, "
        "chưa thành niên, khuyết tật) hoặc dac_biet_nang_nhoc (16 ngày)"
    )
    months_worked: int = Field(
        ge=0, le=MAX_MONTHS, description="Số tháng làm việc cho cùng một người sử dụng lao động"
    )
    days_taken: Decimal = Field(default=Decimal(0), ge=0, description="Số ngày đã nghỉ")

    def calculate(self) -> CalcResult:
        return calc_leave(LeaveInput(self.condition, self.months_worked, Fraction(self.days_taken)))


class CalcTool:
    def __init__(self, args_model: type[CalcArgs], lookup: ArticleLookup) -> None:
        self._args_model = args_model
        self._lookup = lookup
        self.spec = ToolSpec(
            name=args_model.name,
            description=args_model.description,
            parameters=args_model.model_json_schema(),
        )

    def _validate(self, arguments: str) -> CalcArgs | None:
        try:
            return self._args_model.model_validate_json(arguments)
        except ValidationError:
            return None

    def parse(self, arguments: str) -> ToolRequest | None:
        if self._validate(arguments) is None:
            return None
        return ToolRequest(self._args_model.name, self._args_model.label, arguments)

    async def run(self, request: ToolRequest, ctx: ToolContext) -> ToolResult:
        args = self._validate(request.argument)
        if args is None:
            raise ValueError("run() needs a request that parse() accepted")
        result = args.calculate()
        found = (self._lookup(number) for number in result.articles)
        return ToolResult(
            articles=tuple(article for article in found if article),
            calculation=result.render(),
        )


def build_calc_tools(lookup: ArticleLookup) -> dict[str, CalcTool]:
    models: tuple[type[CalcArgs], ...] = (SeveranceArgs, OvertimeArgs, LeaveArgs)
    return {model.name: CalcTool(model, lookup) for model in models}
