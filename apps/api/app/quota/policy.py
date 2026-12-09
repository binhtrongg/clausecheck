"""How many uses each kind of caller gets per day."""

from dataclasses import dataclass

from app.auth.subject import Subject
from ports.quota_repository import QuotaKind


@dataclass(frozen=True)
class QuotaLimits:
    guest_questions: int
    user_questions: int
    user_uploads: int

    def for_subject(self, subject: Subject, kind: QuotaKind) -> int:
        if kind == "questions":
            return self.user_questions if subject.kind == "user" else self.guest_questions
        # Guests cannot upload at all.
        return self.user_uploads if subject.kind == "user" else 0
