"""UserRepository, QuotaRepository, RunLog and FeedbackRepository behave the same way."""

import asyncio
from datetime import UTC, date, datetime

from app.composition.storage import Repositories
from ports.feedback_repository import Feedback
from ports.quota_repository import QuotaUsage
from ports.run_log import RunRecord
from tests.contract.repositories import repositories

__all__ = ["repositories"]  # the shared fixture

NOW = datetime(2026, 12, 9, 8, tzinfo=UTC)
DAY = date(2026, 12, 9)


async def test_a_google_account_is_created_once(repositories: Repositories) -> None:
    first = await repositories.users.get_or_create("sub-1", NOW)
    again = await repositories.users.get_or_create("sub-1", NOW)
    assert first == again
    assert await repositories.users.get(first.id) == first
    assert await repositories.users.get("missing") is None


async def test_concurrent_consumes_never_pass_the_limit(repositories: Repositories) -> None:
    quota = repositories.quota
    taken = await asyncio.gather(*(quota.consume("s", DAY, "questions", 3) for _ in range(10)))
    assert sum(taken) == 3
    assert await quota.usage("s", DAY) == QuotaUsage(questions=3)


async def test_refund_gives_one_use_back_and_stops_at_zero(repositories: Repositories) -> None:
    quota = repositories.quota
    await quota.consume("s", DAY, "uploads", 1)
    await quota.refund("s", DAY, "uploads")
    await quota.refund("s", DAY, "uploads")
    assert await quota.usage("s", DAY) == QuotaUsage()
    assert await quota.consume("s", DAY, "uploads", 0) is False


async def test_a_run_is_stored_without_any_text(repositories: Repositories) -> None:
    run = RunRecord("r1", "s", "completed", 12, 3, 4, NOW, intent="legal_qa", tool_calls=2)
    await repositories.run_log.record(run)
    assert await repositories.run_log.get("r1") == run
    assert await repositories.run_log.get("missing") is None


async def test_a_new_rating_replaces_the_old_one(repositories: Repositories) -> None:
    await repositories.feedback.save(Feedback("r1", "s", "up", NOW))
    await repositories.feedback.save(Feedback("r1", "s", "down", NOW))
    assert await repositories.feedback.get("r1") == Feedback("r1", "s", "down", NOW)
    assert await repositories.feedback.get("missing") is None
