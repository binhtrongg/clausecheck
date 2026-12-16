"""Overtime pay (Article 98(1)) and the monthly overtime cap (Article 107(2)(b))."""

from decimal import ROUND_HALF_UP, Decimal

WEEKDAY_RATE = Decimal("1.5")  # Article 98(1)(a)
WEEKLY_REST_DAY_RATE = Decimal("2")  # Article 98(1)(b)
HOLIDAY_RATE = Decimal("3")  # Article 98(1)(c), before the holiday pay itself
MONTHLY_CAP_HOURS = 40  # Article 107(2)(b)


def daytime_overtime_pay(
    monthly_salary: int, days_per_month: int, hours_per_day: int, hours: int, rate: Decimal
) -> int:
    """Minimum daytime overtime pay, rounded to whole dong only at the end.

    The hourly conversion (salary / days / hours) is the one stated in the question,
    not a rule taken from the Code.
    """
    amount = Decimal(monthly_salary) * rate * hours / (days_per_month * hours_per_day)
    return int(amount.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def remaining_monthly_hours(worked_overtime: int) -> int:
    """Hours left under the ordinary cap; Article 108 special cases are not covered."""
    return max(MONTHLY_CAP_HOURS - worked_overtime, 0)


def q203() -> int:
    return daytime_overtime_pay(12_000_000, 26, 8, 3, WEEKDAY_RATE)


def q204() -> int:
    return daytime_overtime_pay(12_000_000, 26, 8, 8, WEEKLY_REST_DAY_RATE)


def q210() -> int:
    return MONTHLY_CAP_HOURS


def q407() -> int:
    # Hourly-paid worker: 300% of the hourly wage for each holiday overtime hour (98(1)(c)).
    return int(Decimal(100_000) * 4 * HOLIDAY_RATE)


def hb03() -> int:
    # A daily wage of 400,000 over 8 hours: one "month" of one day.
    return daytime_overtime_pay(400_000, 1, 8, 6, HOLIDAY_RATE)
