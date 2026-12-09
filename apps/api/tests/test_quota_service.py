"""Daily uses: guests are limited by cookie and by address, users by account, no guest uploads."""

import asyncio

from adapters.fakes.accounts import InMemoryQuotaRepository
from adapters.system_clock import SystemClock
from app.auth.subject import Subject
from app.quota.policy import QuotaLimits
from app.quota.service import QuotaService
from tests.slice.support import quota_service

GUEST_A = Subject("g_a", "guest")
GUEST_B = Subject("g_b", "guest")
USER = Subject("u1", "user")


def _service(questions: int = 2, ip_questions: int | None = None) -> QuotaService:
    return quota_service(questions, ip_questions)


async def test_a_guest_runs_out_after_the_limit() -> None:
    service = _service(2)
    first = await service.consume(GUEST_A, "1.1.1.1", "questions")
    second = await service.consume(GUEST_A, "1.1.1.1", "questions")
    assert first is not None and second is not None
    assert (first.remaining, second.remaining) == (1, 0)
    assert await service.consume(GUEST_A, "1.1.1.1", "questions") is None


async def test_new_cookies_from_one_address_share_that_address_limit() -> None:
    service = _service(5, ip_questions=2)
    await service.consume(GUEST_A, "1.1.1.1", "questions")
    await service.consume(GUEST_B, "1.1.1.1", "questions")
    assert await service.consume(Subject("g_c", "guest"), "1.1.1.1", "questions") is None
    assert await service.consume(Subject("g_c", "guest"), "2.2.2.2", "questions") is not None


async def test_a_refused_guest_keeps_the_use_it_had_not_spent() -> None:
    service = _service(1)
    await service.consume(GUEST_A, "1.1.1.1", "questions")
    # B is under its own limit but the address is full: B must not lose a use.
    assert await service.consume(GUEST_B, "1.1.1.1", "questions") is None
    assert (await service.remaining(GUEST_B, "2.2.2.2")).questions_remaining == 1


async def test_a_refund_gives_the_use_back_to_every_key() -> None:
    service = _service(1)
    ticket = await service.consume(GUEST_A, "1.1.1.1", "questions")
    assert ticket is not None
    assert await service.refund(ticket) == 1
    assert await service.consume(GUEST_B, "1.1.1.1", "questions") is not None


async def test_users_have_their_own_limit_and_ignore_the_address() -> None:
    service = _service(1)
    assert await service.consume(USER, "1.1.1.1", "questions") is not None
    assert await service.consume(USER, "1.1.1.1", "questions") is None
    assert await service.consume(Subject("u2", "user"), "1.1.1.1", "questions") is not None


async def test_guests_cannot_upload_and_users_can_up_to_the_limit() -> None:
    service = _service(2)
    assert await service.consume(GUEST_A, "1.1.1.1", "uploads") is None
    assert (await service.remaining(GUEST_A, "1.1.1.1")).uploads_remaining == 0
    assert (await service.remaining(USER, "1.1.1.1")).uploads_remaining == 2
    taken = [await service.consume(USER, "1.1.1.1", "uploads") for _ in range(3)]
    assert [t is not None for t in taken] == [True, True, False]


async def test_parallel_requests_cannot_pass_the_limit() -> None:
    service = _service(3)
    tickets = await asyncio.gather(
        *(service.consume(USER, "1.1.1.1", "questions") for _ in range(10))
    )
    assert sum(t is not None for t in tickets) == 3


async def test_the_address_is_not_stored_in_clear() -> None:
    repository = InMemoryQuotaRepository()
    limits = QuotaLimits(1, 1, 1, 1)
    service = QuotaService(repository, SystemClock(), limits, b"key")
    await service.consume(GUEST_A, "1.1.1.1", "questions")
    stored = {subject for subject, _ in repository._usage}  # noqa: SLF001  # what the table would hold
    assert stored == {"g_a", next(s for s in stored if s.startswith("ip_"))}
    assert not any("1.1.1.1" in subject for subject in stored)


async def test_the_address_limit_is_looser_than_the_cookie_limit() -> None:
    service = _service(1, ip_questions=3)
    for index in range(3):
        assert await service.consume(Subject(f"g_{index}", "guest"), "1.1.1.1", "questions")
    assert await service.consume(Subject("g_9", "guest"), "1.1.1.1", "questions") is None


async def test_a_signed_in_user_is_never_stopped_by_the_address() -> None:
    service = _service(5, ip_questions=1)
    await service.consume(GUEST_A, "1.1.1.1", "questions")  # the address is now full
    ticket = await service.consume(USER, "1.1.1.1", "questions")
    assert ticket is not None and ticket.keys == ("u1",)
    assert (await service.remaining(USER, "1.1.1.1")).questions_remaining == 4
    assert (await service.remaining(GUEST_B, "1.1.1.1")).questions_remaining == 0
