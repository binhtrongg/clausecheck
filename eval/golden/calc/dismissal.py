"""Minimum payment after an unlawful dismissal with reinstatement (Article 41(1))."""

EXTRA_MONTHS = 2  # Article 41(1): at least two months of contract salary on top of back pay


def minimum_payment_with_reinstatement(monthly_salary: int, months_not_working: int) -> int:
    """Back pay for the idle months plus the two-month minimum, insurance excluded."""
    if monthly_salary < 0 or months_not_working < 0:
        raise ValueError("salary and months must not be negative")
    return (months_not_working + EXTRA_MONTHS) * monthly_salary


def hb07() -> int:
    return minimum_payment_with_reinstatement(12_000_000, 3)
