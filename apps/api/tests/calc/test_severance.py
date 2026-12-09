"""Severance and job-loss allowance. Every expected amount below was worked out by hand."""

import pytest

from agent.calc.severance import (
    PartialYearRule,
    SeveranceInput,
    SeveranceKind,
    calc_severance,
    years_of_service,
)

SALARY = 10_000_000


def _amount(
    kind: SeveranceKind,
    months: int,
    *,
    salary: int = SALARY,
    insurance: int = 0,
    paid: int = 0,
    rule: PartialYearRule = PartialYearRule.DECREE,
) -> str:
    result = calc_severance(SeveranceInput(kind, months, salary, insurance, paid, rule))
    return result.conclusion


def test_exactly_twelve_months_is_one_year_and_half_a_month_of_salary() -> None:
    # 1 year x 1/2 month x 10,000,000
    assert _amount(SeveranceKind.RESIGNATION, 12).endswith("= 5.000.000 đồng")


def test_eleven_months_gets_nothing() -> None:
    result = calc_severance(SeveranceInput(SeveranceKind.RESIGNATION, 11, SALARY))
    assert result.conclusion.endswith("0 đồng")
    assert result.articles == (46,)


def test_odd_months_up_to_six_count_half_a_year_under_the_decree_rule() -> None:
    # 5 years 3 months -> 5.5 years x 1/2 = 2.75 months
    assert _amount(SeveranceKind.RESIGNATION, 63).endswith("= 27.500.000 đồng")
    assert _amount(SeveranceKind.RESIGNATION, 66).endswith("= 27.500.000 đồng")


def test_more_than_six_odd_months_count_a_full_year() -> None:
    # 5 years 7 months -> 6 years x 1/2 = 3 months
    assert _amount(SeveranceKind.RESIGNATION, 67).endswith("= 30.000.000 đồng")


def test_exact_rule_keeps_the_odd_months_in_proportion() -> None:
    # 63 months = 5.25 years x 1/2 = 2.625 months
    exact = _amount(SeveranceKind.RESIGNATION, 63, rule=PartialYearRule.EXACT)
    assert exact.endswith("= 26.250.000 đồng")


def test_unemployment_insurance_months_are_deducted() -> None:
    # (60 - 24) months = 3 years x 1/2 = 1.5 months x 12,000,000
    amount = _amount(SeveranceKind.RESIGNATION, 60, salary=12_000_000, insurance=24)
    assert amount.endswith("= 18.000.000 đồng")


def test_months_already_paid_out_are_deducted() -> None:
    # (48 - 12) months = 3 years -> 1.5 months
    assert _amount(SeveranceKind.RESIGNATION, 48, paid=12).endswith("= 15.000.000 đồng")


def test_half_a_dong_rounds_up() -> None:
    # 0.5 x 10,000,001 = 5,000,000.5
    assert _amount(SeveranceKind.RESIGNATION, 12, salary=10_000_001).endswith("5.000.001 đồng")


def test_job_loss_pays_one_month_per_year() -> None:
    # 3 years x 1 month
    assert _amount(SeveranceKind.JOB_LOSS, 36).endswith("= 30.000.000 đồng")


def test_job_loss_pays_at_least_two_months() -> None:
    # 1 year would be 1 month, but Điều 47.1 sets a floor of 2 months
    result = calc_severance(SeveranceInput(SeveranceKind.JOB_LOSS, 12, 9_000_000))
    assert result.conclusion.endswith("= 18.000.000 đồng")
    assert result.articles == (47,)


def test_job_loss_with_odd_months() -> None:
    # 5 years 3 months -> 5.5 years x 1 month
    assert _amount(SeveranceKind.JOB_LOSS, 63).endswith("= 55.000.000 đồng")


def test_job_loss_below_twelve_months_gets_nothing() -> None:
    assert _amount(SeveranceKind.JOB_LOSS, 11).endswith("0 đồng")


@pytest.mark.parametrize(
    ("months", "years"),
    [(0, 0), (6, 0.5), (12, 1), (13, 1.5), (18, 1.5), (19, 2), (24, 2)],
)
def test_years_of_service_under_the_decree_rule(months: int, years: float) -> None:
    assert float(years_of_service(months, PartialYearRule.DECREE)) == years


def test_the_result_cites_the_odd_months_rule_as_unverified() -> None:
    text = calc_severance(SeveranceInput(SeveranceKind.RESIGNATION, 63, SALARY)).render()
    assert "chưa đối chiếu" in text
    assert "Điều 46.2" in text
