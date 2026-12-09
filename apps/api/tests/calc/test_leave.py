"""Annual leave (Điều 113, 114). Expected days were worked out by hand."""

from fractions import Fraction

import pytest

from agent.calc.leave import LeaveInput, WorkCondition, calc_leave


def _days(condition: WorkCondition, months: int, taken: str = "0") -> str:
    return calc_leave(LeaveInput(condition, months, Fraction(taken))).conclusion


@pytest.mark.parametrize(
    ("condition", "months", "expected"),
    [
        (WorkCondition.NORMAL, 12, "12 ngày"),
        (WorkCondition.HEAVY, 12, "14 ngày"),
        (WorkCondition.EXTRA_HEAVY, 12, "16 ngày"),
        (WorkCondition.NORMAL, 59, "12 ngày"),  # one month short of 5 years
        (WorkCondition.NORMAL, 60, "13 ngày"),  # exactly 5 years
        (WorkCondition.NORMAL, 119, "13 ngày"),
        (WorkCondition.NORMAL, 120, "14 ngày"),
        (WorkCondition.HEAVY, 60, "15 ngày"),
    ],
)
def test_base_days_plus_one_day_per_full_five_years(
    condition: WorkCondition, months: int, expected: str
) -> None:
    assert _days(condition, months).startswith(expected)


def test_under_twelve_months_is_prorated_by_months() -> None:
    assert _days(WorkCondition.NORMAL, 6).startswith("6 ngày")  # 12 x 6/12
    assert _days(WorkCondition.HEAVY, 5).startswith("5,83 ngày")  # 14 x 5/12 = 5.8333


def test_zero_months_gives_zero_days() -> None:
    assert _days(WorkCondition.NORMAL, 0).startswith("0 ngày")


def test_days_already_taken_are_subtracted() -> None:
    assert _days(WorkCondition.NORMAL, 12, "3").endswith("đã nghỉ 3, còn 9")


def test_remaining_days_never_go_below_zero() -> None:
    assert _days(WorkCondition.NORMAL, 12, "15").endswith("còn 0")


def test_seniority_article_is_cited_only_from_twelve_months() -> None:
    assert calc_leave(LeaveInput(WorkCondition.NORMAL, 11)).articles == (113,)
    assert calc_leave(LeaveInput(WorkCondition.NORMAL, 12)).articles == (113, 114)
