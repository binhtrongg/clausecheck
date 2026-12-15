"""Annual leave for normal working conditions (Articles 113 and 114)."""

BASE_DAYS = 12  # Article 113(1)(a)
HEAVY_WORK_BASE_DAYS = 14  # Article 113(1)(b): minors, disabled, heavy or hazardous work
MONTHS_PER_YEAR = 12
SENIORITY_STEP_YEARS = 5  # Article 114: one extra day per full 5 years


def full_year_leave_days(years_with_employer: int, base_days: int = BASE_DAYS) -> int:
    if years_with_employer < 1:
        raise ValueError("under 12 months is pro-rated, see prorated_leave_days")
    return base_days + years_with_employer // SENIORITY_STEP_YEARS


def prorated_leave_days(months_worked: int, base_days: int = BASE_DAYS) -> int:
    """Article 113(2). Fractional results are rejected: the corpus has no rounding rule."""
    if not 0 <= months_worked < MONTHS_PER_YEAR:
        raise ValueError("pro-rating applies to less than 12 months")
    days, remainder = divmod(base_days * months_worked, MONTHS_PER_YEAR)
    if remainder:
        raise ValueError("fractional leave days")
    return days


def q205() -> int:
    return full_year_leave_days(11)


def q206() -> int:
    return prorated_leave_days(6)


def hb04() -> int:
    return full_year_leave_days(12, HEAVY_WORK_BASE_DAYS)


def hb05() -> int:
    return prorated_leave_days(6, HEAVY_WORK_BASE_DAYS)
