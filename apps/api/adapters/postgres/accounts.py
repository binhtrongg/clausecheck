"""Users, quota counters and consents in Postgres."""

import uuid
from datetime import date, datetime

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import InstrumentedAttribute

from adapters.postgres.engine import Sessions
from adapters.postgres.models import ConsentRow, QuotaRow, UserRow
from adapters.postgres.values import literal
from ports.consent_repository import Consent, SubjectKind
from ports.quota_repository import QuotaKind, QuotaUsage
from ports.user_repository import User

SUBJECT_KINDS: tuple[SubjectKind, ...] = ("guest", "user")


def _user(row: UserRow) -> User:
    return User(row.id, row.google_sub, row.created_at)


class PostgresUserRepository:
    def __init__(self, sessions: Sessions) -> None:
        self._sessions = sessions

    async def get_or_create(self, google_sub: str, now: datetime) -> User:
        added = insert(UserRow).values(id=uuid.uuid4().hex, google_sub=google_sub, created_at=now)
        async with self._sessions.begin() as session:
            await session.execute(added.on_conflict_do_nothing(index_elements=["google_sub"]))
            found = select(UserRow).where(UserRow.google_sub == google_sub)
            return _user((await session.execute(found)).scalar_one())

    async def get(self, user_id: str) -> User | None:
        async with self._sessions() as session:
            row = await session.get(UserRow, user_id)
            return _user(row) if row else None


class PostgresQuotaRepository:
    def __init__(self, sessions: Sessions) -> None:
        self._sessions = sessions

    async def consume(self, subject_id: str, day: date, kind: QuotaKind, limit: int) -> bool:
        if limit <= 0:
            return False
        column = _column(kind)
        statement = (
            insert(QuotaRow)
            .values(
                subject_id=subject_id,
                day=day,
                questions=int(kind == "questions"),
                uploads=int(kind == "uploads"),
            )
            .on_conflict_do_update(
                index_elements=["subject_id", "day"],
                set_={kind: column + 1},
                where=column < limit,
            )
            .returning(QuotaRow.subject_id)
        )
        async with self._sessions.begin() as session:
            return (await session.execute(statement)).first() is not None

    async def refund(self, subject_id: str, day: date, kind: QuotaKind) -> None:
        column = _column(kind)
        statement = (
            update(QuotaRow)
            .where(QuotaRow.subject_id == subject_id, QuotaRow.day == day, column > 0)
            .values({kind: column - 1})
        )
        async with self._sessions.begin() as session:
            await session.execute(statement)

    async def usage(self, subject_id: str, day: date) -> QuotaUsage:
        async with self._sessions() as session:
            row = await session.get(QuotaRow, (subject_id, day))
            return QuotaUsage(row.questions, row.uploads) if row else QuotaUsage()


class PostgresConsentRepository:
    def __init__(self, sessions: Sessions) -> None:
        self._sessions = sessions

    async def record(self, consent: Consent) -> None:
        added = insert(ConsentRow).values(
            subject_id=consent.subject_id,
            notice_version=consent.notice_version,
            subject_kind=consent.subject_kind,
            accepted_at=consent.accepted_at,
        )
        async with self._sessions.begin() as session:
            await session.execute(added.on_conflict_do_nothing())

    async def get(self, subject_id: str, notice_version: str) -> Consent | None:
        async with self._sessions() as session:
            row = await session.get(ConsentRow, (subject_id, notice_version))
            if row is None:
                return None
            kind = literal(row.subject_kind, SUBJECT_KINDS)
            return Consent(row.subject_id, kind, row.notice_version, row.accepted_at)


def _column(kind: QuotaKind) -> InstrumentedAttribute[int]:
    return QuotaRow.questions if kind == "questions" else QuotaRow.uploads
