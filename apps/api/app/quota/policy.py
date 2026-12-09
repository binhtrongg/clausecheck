"""How many uses each kind of caller gets per day."""

from dataclasses import dataclass

from app.auth.subject import Subject
from ports.quota_repository import QuotaKind


@dataclass(frozen=True)
class QuotaLimits:
    guest_cookie_questions: int
    guest_ip_questions: int
    user_questions: int
    user_uploads: int

    def for_subject(self, subject: Subject, kind: QuotaKind) -> int:
        """The limit on the subject's own id (the cookie for a guest)."""
        if kind == "questions":
            return self.user_questions if subject.kind == "user" else self.guest_cookie_questions
        # Guests cannot upload at all.
        return self.user_uploads if subject.kind == "user" else 0

    def for_address(self, kind: QuotaKind) -> int:
        """The limit on a guest's network address; signed-in users are never counted by it."""
        return self.guest_ip_questions if kind == "questions" else 0
