import pytest
from eval.golden.calc.dismissal import minimum_payment_with_reinstatement
from eval.golden.calc.leave import (
    HEAVY_WORK_BASE_DAYS,
    full_year_leave_days,
    prorated_leave_days,
)
from eval.golden.calc.overtime import (
    HOLIDAY_RATE,
    WEEKDAY_RATE,
    daytime_overtime_pay,
    q407,
    remaining_monthly_hours,
)
from eval.golden.calc.probation import minimum_probation_salary
from eval.golden.calc.severance import (
    countable_years,
    job_loss_allowance,
    q408,
    severance_pay,
)


def test_severance_subtracts_unemployment_insured_years() -> None:
    assert severance_pay(worked=8, insured=5, average_salary=15_000_000) == 22_500_000
    assert severance_pay(worked=6, insured=6, average_salary=20_000_000) == 0


def test_job_loss_allowance_has_a_two_month_floor() -> None:
    assert job_loss_allowance(worked=10, insured=9, average_salary=12_000_000) == 24_000_000
    assert job_loss_allowance(worked=10, insured=10, average_salary=12_000_000) == 24_000_000
    assert job_loss_allowance(worked=10, insured=5, average_salary=12_000_000) == 60_000_000


def test_service_periods_must_be_consistent() -> None:
    with pytest.raises(ValueError):
        countable_years(worked=3, insured=4)


def test_overtime_pay_rounds_only_the_final_amount() -> None:
    assert daytime_overtime_pay(12_000_000, 26, 8, 3, WEEKDAY_RATE) == 259_615


def test_remaining_monthly_hours_never_negative() -> None:
    assert remaining_monthly_hours(36) == 4
    assert remaining_monthly_hours(45) == 0


@pytest.mark.parametrize(("years", "days"), [(4, 12), (5, 13), (10, 14), (11, 14)])
def test_seniority_adds_one_day_per_full_five_years(years: int, days: int) -> None:
    assert full_year_leave_days(years) == days


def test_prorated_leave_refuses_to_invent_a_rounding_rule() -> None:
    assert prorated_leave_days(6) == 6
    with pytest.raises(ValueError):
        prorated_leave_days(12)


def test_probation_floor_rounds_up() -> None:
    assert minimum_probation_salary(18_000_000) == 15_300_000
    assert minimum_probation_salary(101) == 86


def test_heavy_work_leave_uses_fourteen_base_days() -> None:
    assert full_year_leave_days(12, HEAVY_WORK_BASE_DAYS) == 16
    assert prorated_leave_days(6, HEAVY_WORK_BASE_DAYS) == 7


def test_reinstatement_payment_is_back_pay_plus_two_months() -> None:
    assert minimum_payment_with_reinstatement(12_000_000, 3) == 60_000_000
    assert minimum_payment_with_reinstatement(12_000_000, 0) == 24_000_000


def test_holiday_overtime_for_a_daily_wage_is_three_times_the_hourly_rate() -> None:
    assert daytime_overtime_pay(400_000, 1, 8, 6, HOLIDAY_RATE) == 900_000


def test_golden_q407_and_q408_match_the_labelled_answers() -> None:
    assert q407() == 1_200_000
    assert q408() == 30_000_000
