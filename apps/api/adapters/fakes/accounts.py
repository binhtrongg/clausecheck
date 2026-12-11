"""In-memory users, quota counters and consents."""

import uuid
from dataclasses import replace
from datetime import date, datetime

from ports.consent_repository import Consent
from ports.quota_repository import QuotaKind, QuotaUsage
from ports.user_repository import User


class InMemoryUserRepository:
    def __init__(self) -> None:
        self._users: dict[str, User] = {}

    async def get_or_create(self, google_sub: str, now: datetime) -> User:
        for user in self._users.values():
            if user.google_sub == google_sub:
                return user
        user = User(uuid.uuid4().hex, google_sub, now)
        self._users[user.id] = user
        return user

    async def get(self, user_id: str) -> User | None:
        return self._users.get(user_id)


class InMemoryConsentRepository:
    def __init__(self) -> None:
        self._consents: dict[tuple[str, str], Consent] = {}

    async def record(self, consent: Consent) -> None:
        self._consents.setdefault((consent.subject_id, consent.notice_version), consent)

    async def get(self, subject_id: str, notice_version: str) -> Consent | None:
        return self._consents.get((subject_id, notice_version))


class InMemoryQuotaRepository:
    def __init__(self) -> None:
        self._usage: dict[tuple[str, date], QuotaUsage] = {}

    async def consume(self, subject_id: str, day: date, kind: QuotaKind, limit: int) -> bool:
        # No await between the read and the write, so this is atomic on one event loop.
        usage = self._usage.get((subject_id, day), QuotaUsage())
        if getattr(usage, kind) >= limit:
            return False
        self._usage[(subject_id, day)] = _changed(usage, kind, 1)
        return True

    async def refund(self, subject_id: str, day: date, kind: QuotaKind) -> None:
        usage = self._usage.get((subject_id, day), QuotaUsage())
        if getattr(usage, kind) > 0:
            self._usage[(subject_id, day)] = _changed(usage, kind, -1)

    async def usage(self, subject_id: str, day: date) -> QuotaUsage:
        return self._usage.get((subject_id, day), QuotaUsage())


def _changed(usage: QuotaUsage, kind: QuotaKind, by: int) -> QuotaUsage:
    if kind == "questions":
        return replace(usage, questions=usage.questions + by)
    return replace(usage, uploads=usage.uploads + by)
