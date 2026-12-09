"""QuotaRepository port: how many questions and uploads a subject used on a day."""

from dataclasses import dataclass
from datetime import date
from typing import Literal, Protocol

QuotaKind = Literal["questions", "uploads"]


@dataclass(frozen=True)
class QuotaUsage:
    questions: int = 0
    uploads: int = 0


class QuotaRepository(Protocol):
    async def consume(self, subject_id: str, day: date, kind: QuotaKind, limit: int) -> bool:
        """Count one use unless the limit is reached; atomic under concurrency."""
        ...

    async def refund(self, subject_id: str, day: date, kind: QuotaKind) -> None:
        """Give one use back; the count never goes below zero."""
        ...

    async def usage(self, subject_id: str, day: date) -> QuotaUsage: ...
