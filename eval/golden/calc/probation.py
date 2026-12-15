"""Minimum probation salary (Article 26)."""

MINIMUM_PERCENT = 85


def minimum_probation_salary(job_salary: int) -> int:
    """Rounded up, because Article 26 sets a floor."""
    return -(-job_salary * MINIMUM_PERCENT // 100)


def q207() -> int:
    return minimum_probation_salary(18_000_000)


def hb06() -> int:
    return minimum_probation_salary(25_000_000)
