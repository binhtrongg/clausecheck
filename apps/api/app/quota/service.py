"""Spend and give back daily uses. Guests are limited by cookie and by network address."""

import hashlib
import hmac
from dataclasses import dataclass
from datetime import date

from app.auth.subject import Subject
from app.quota.policy import QuotaLimits
from contract.models import Quota
from ports.clock import Clock
from ports.quota_repository import QuotaKind, QuotaRepository

IP_SUBJECT_PREFIX = "ip_"
IP_HASH_CHARS = 32


@dataclass(frozen=True)
class QuotaTicket:
    """What one spend took, so that exactly that can be given back."""

    kind: QuotaKind
    day: date
    keys: tuple[str, ...]
    remaining: int


class QuotaService:
    def __init__(
        self, repository: QuotaRepository, clock: Clock, limits: QuotaLimits, ip_key: bytes
    ) -> None:
        self._repository = repository
        self._clock = clock
        self._limits = limits
        self._ip_key = ip_key

    def _ip_subject(self, client_ip: str) -> str:
        # Only a keyed hash of the address is stored.
        digest = hmac.new(self._ip_key, client_ip.encode(), hashlib.sha256).hexdigest()
        return f"{IP_SUBJECT_PREFIX}{digest[:IP_HASH_CHARS]}"

    def _keys(self, subject: Subject, client_ip: str) -> tuple[str, ...]:
        if subject.kind == "user":
            return (subject.id,)
        return (subject.id, self._ip_subject(client_ip))

    async def consume(
        self, subject: Subject, client_ip: str, kind: QuotaKind
    ) -> QuotaTicket | None:
        """Take one use from every key; None, with nothing taken, if any key is at its limit."""
        limit = self._limits.for_subject(subject, kind)
        day = self._clock.now().date()
        taken: list[str] = []
        for key in self._keys(subject, client_ip):
            if not await self._repository.consume(key, day, kind, limit):
                await self._give_back(taken, day, kind)
                return None
            taken.append(key)
        ticket = QuotaTicket(kind, day, tuple(taken), 0)
        return QuotaTicket(kind, day, ticket.keys, await self._left(ticket.keys, day, kind, limit))

    async def refund(self, ticket: QuotaTicket) -> int:
        """Give the use back and return how many are left."""
        await self._give_back(ticket.keys, ticket.day, ticket.kind)
        return ticket.remaining + 1

    async def _give_back(
        self, keys: tuple[str, ...] | list[str], day: date, kind: QuotaKind
    ) -> None:
        for key in keys:
            await self._repository.refund(key, day, kind)

    async def _left(self, keys: tuple[str, ...], day: date, kind: QuotaKind, limit: int) -> int:
        counts = []
        for key in keys:
            usage = await self._repository.usage(key, day)
            counts.append(usage.questions if kind == "questions" else usage.uploads)
        return max(limit - max(counts), 0)

    async def remaining(self, subject: Subject, client_ip: str) -> Quota:
        day = self._clock.now().date()
        keys = self._keys(subject, client_ip)
        questions = self._limits.for_subject(subject, "questions")
        uploads = self._limits.for_subject(subject, "uploads")
        return Quota(
            questions_remaining=await self._left(keys, day, "questions", questions),
            uploads_remaining=await self._left(keys[:1], day, "uploads", uploads),
        )
