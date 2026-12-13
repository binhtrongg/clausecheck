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

    @property
    def signed_in_daily_questions(self) -> int:
        """What signing in is worth, for the message a guest gets on running out."""
        return self._limits.user_questions

    def _ip_subject(self, client_ip: str) -> str:
        # Only a keyed hash of the address is stored.
        digest = hmac.new(self._ip_key, client_ip.encode(), hashlib.sha256).hexdigest()
        return f"{IP_SUBJECT_PREFIX}{digest[:IP_HASH_CHARS]}"

    def _keys(
        self, subject: Subject, client_ip: str, kind: QuotaKind
    ) -> tuple[tuple[str, int], ...]:
        """Each key with its own limit. A user has one; a guest also has the address."""
        own = (subject.id, self._limits.for_subject(subject, kind))
        if subject.kind == "user":
            return (own,)
        return (own, (self._ip_subject(client_ip), self._limits.for_address(kind)))

    async def consume(
        self, subject: Subject, client_ip: str, kind: QuotaKind
    ) -> QuotaTicket | None:
        """Take one use from every key; None, with nothing taken, if any key is at its limit."""
        day = self._clock.now().date()
        keys = self._keys(subject, client_ip, kind)
        taken: list[str] = []
        for key, limit in keys:
            if not await self._repository.consume(key, day, kind, limit):
                await self._give_back(taken, day, kind)
                return None
            taken.append(key)
        return QuotaTicket(kind, day, tuple(taken), await self._left(keys, day, kind))

    async def refund(self, ticket: QuotaTicket) -> int:
        """Give the use back and return how many are left."""
        await self._give_back(ticket.keys, ticket.day, ticket.kind)
        return ticket.remaining + 1

    async def _give_back(
        self, keys: tuple[str, ...] | list[str], day: date, kind: QuotaKind
    ) -> None:
        for key in keys:
            await self._repository.refund(key, day, kind)

    async def _left(self, keys: tuple[tuple[str, int], ...], day: date, kind: QuotaKind) -> int:
        """The fewest uses left over all keys."""
        lefts = []
        for key, limit in keys:
            usage = await self._repository.usage(key, day)
            used = usage.questions if kind == "questions" else usage.uploads
            lefts.append(max(limit - used, 0))
        return min(lefts)

    async def remaining(self, subject: Subject, client_ip: str) -> Quota:
        day = self._clock.now().date()
        return Quota(
            questions_remaining=await self._left(
                self._keys(subject, client_ip, "questions"), day, "questions"
            ),
            uploads_remaining=await self._left(
                self._keys(subject, client_ip, "uploads")[:1], day, "uploads"
            ),
        )
