"""The consent rules: nothing is sent to a provider before the current notice is accepted."""

from app.auth.subject import Subject
from app.consent.errors import ConsentRequiredError, NoticeOutdatedError
from contract.models import ConsentStatus, DataNotice
from ports.clock import Clock
from ports.consent_repository import Consent, ConsentRepository


class ConsentService:
    def __init__(self, consents: ConsentRepository, clock: Clock, notice: DataNotice) -> None:
        self._consents = consents
        self._clock = clock
        self._notice = notice

    async def status(self, subject: Subject) -> ConsentStatus:
        found = await self._consents.get(subject.id, self._notice.version)
        return ConsentStatus(notice=self._notice, accepted=found is not None)

    async def accept(self, subject: Subject, notice_version: str) -> None:
        if notice_version != self._notice.version:
            raise NoticeOutdatedError(notice_version)
        await self._consents.record(
            Consent(subject.id, subject.kind, notice_version, self._clock.now())
        )

    async def require(self, subject: Subject) -> None:
        if await self._consents.get(subject.id, self._notice.version) is None:
            raise ConsentRequiredError(subject.id)
