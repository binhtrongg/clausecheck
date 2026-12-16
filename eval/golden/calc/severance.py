"""Severance and job-loss allowances (Labour Code 2019, Articles 46 and 47).

Only whole years are accepted: the corpus has no rule for rounding odd months
(Articles 46(4) and 47(4) delegate details to the Government).
"""

from decimal import ROUND_HALF_UP, Decimal

SEVERANCE_MONTHS_PER_YEAR = Decimal("0.5")  # Article 46(1)
JOB_LOSS_MONTHS_PER_YEAR = Decimal("1")  # Article 47(1)
JOB_LOSS_MINIMUM_MONTHS = Decimal("2")  # Article 47(1)
MINIMUM_SERVICE_YEARS = 1  # Articles 46(1) and 47(1): at least 12 months


def countable_years(worked: int, insured: int, already_paid: int = 0) -> int:
    """Time worked minus unemployment-insured and already compensated time (46(2), 47(2))."""
    years = worked - insured - already_paid
    if min(worked, insured, already_paid) < 0 or years < 0:
        raise ValueError("inconsistent service periods")
    return years


def _dong(amount: Decimal) -> int:
    return int(amount.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def severance_pay(worked: int, insured: int, average_salary: int) -> int:
    """average_salary is the mean of the last 6 contract months (46(3))."""
    if worked < MINIMUM_SERVICE_YEARS:
        return 0
    return _dong(countable_years(worked, insured) * SEVERANCE_MONTHS_PER_YEAR * average_salary)


def job_loss_allowance(worked: int, insured: int, average_salary: int) -> int:
    """average_salary is the mean of the last 6 contract months (47(3))."""
    if worked < MINIMUM_SERVICE_YEARS:
        return 0
    months = countable_years(worked, insured) * JOB_LOSS_MONTHS_PER_YEAR
    return _dong(max(months, JOB_LOSS_MINIMUM_MONTHS) * average_salary)


def q201() -> int:
    return severance_pay(worked=8, insured=5, average_salary=15_000_000)


def q202() -> int:
    return job_loss_allowance(worked=10, insured=9, average_salary=12_000_000)


def q208() -> int:
    return severance_pay(worked=6, insured=6, average_salary=20_000_000)


def hb01() -> int:
    return severance_pay(worked=6, insured=0, average_salary=11_000_000)


def hb02() -> int:
    return job_loss_allowance(worked=6, insured=1, average_salary=16_000_000)


def q408() -> int:
    return severance_pay(worked=8, insured=5, average_salary=20_000_000)
