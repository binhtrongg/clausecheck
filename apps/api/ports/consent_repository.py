"""ConsentRepository port: who accepted which version of the data notice, and when."""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol

SubjectKind = Literal["guest", "user"]


@dataclass(frozen=True)
class Consent:
    subject_id: str
    subject_kind: SubjectKind
    notice_version: str
    accepted_at: datetime


class ConsentRepository(Protocol):
    async def record(self, consent: Consent) -> None:
        """Store the acceptance; a repeat for the same version keeps the first time."""
        ...

    async def get(self, subject_id: str, notice_version: str) -> Consent | None: ...
