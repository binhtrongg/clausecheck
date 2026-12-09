"""Overtime pay (Điều 98). Expected amounts were worked out by hand."""

from fractions import Fraction

from agent.calc.overtime import DayType, OvertimeInput, calc_overtime

HOURLY = Fraction(50_000)


def _pay(day: DayType, hours: int, night: int = 0, hourly: Fraction = HOURLY) -> str:
    return calc_overtime(OvertimeInput(day, Fraction(hours), hourly, Fraction(night))).conclusion


def test_weekday_overtime_is_paid_at_150_percent() -> None:
    assert _pay(DayType.WEEKDAY, 2).endswith("= 150.000 đồng")  # 2 x 50,000 x 1.5


def test_weekly_rest_day_overtime_is_paid_at_200_percent() -> None:
    assert _pay(DayType.WEEKLY_REST, 3).endswith("= 300.000 đồng")  # 3 x 50,000 x 2


def test_holiday_overtime_is_paid_at_300_percent() -> None:
    assert _pay(DayType.HOLIDAY, 8).endswith("= 1.200.000 đồng")  # 8 x 50,000 x 3


def test_weekday_night_overtime_is_paid_at_210_percent() -> None:
    # 150% + 30% + 20% x 150% = 210%; 2 x 50,000 x 2.1
    assert _pay(DayType.WEEKDAY, 2, night=2).endswith("= 210.000 đồng")


def test_overtime_split_between_day_and_night() -> None:
    # 2 day hours x 1.5 + 1 night hour x 2.1 = 5.1 hours-equivalent x 50,000
    assert _pay(DayType.WEEKDAY, 3, night=1).endswith("= 255.000 đồng")


def test_fractional_hourly_wage_is_rounded_only_at_the_end() -> None:
    # 10,000,000 / 208 x 1.5 = 72,115.38...
    hourly = Fraction(10_000_000, 208)
    assert _pay(DayType.WEEKDAY, 1, hourly=hourly).endswith("= 72.115 đồng")


def test_holiday_result_says_daily_paid_workers_get_holiday_pay_on_top() -> None:
    result = calc_overtime(OvertimeInput(DayType.HOLIDAY, Fraction(1), HOURLY))
    assert any("chưa kể tiền lương ngày lễ" in note for note in result.notes)
    assert result.articles == (98,)


def test_night_rule_is_flagged_as_unverified_only_when_it_applies() -> None:
    day = calc_overtime(OvertimeInput(DayType.WEEKDAY, Fraction(1), HOURLY)).render()
    night = calc_overtime(OvertimeInput(DayType.WEEKDAY, Fraction(1), HOURLY, Fraction(1))).render()
    assert "Điều 98.3" not in day
    assert "Điều 98.3" in night
