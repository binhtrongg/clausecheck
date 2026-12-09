"""FeedbackRepository port: one rating per run; a new one replaces it."""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol

Rating = Literal["up", "down"]


@dataclass(frozen=True)
class Feedback:
    run_id: str
    subject_id: str
    value: Rating
    created_at: datetime
    note: str | None = None


class FeedbackRepository(Protocol):
    async def save(self, feedback: Feedback) -> None: ...

    async def get(self, run_id: str) -> Feedback | None: ...
