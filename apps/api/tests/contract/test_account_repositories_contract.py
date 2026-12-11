"""UserRepository, QuotaRepository, RunLog and FeedbackRepository behave the same way."""

import asyncio
from datetime import UTC, date, datetime, timedelta

from app.composition.storage import Repositories
from ports.consent_repository import Consent
from ports.daily_cost import DailyCost
from ports.feedback_repository import Feedback
from ports.quota_repository import QuotaUsage
from ports.run_log import PlanRound, RunRecord, RunTimings
from ports.usage_meter import LlmCall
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


async def test_a_consent_is_kept_per_caller_and_notice_version(
    repositories: Repositories,
) -> None:
    consents = repositories.consents
    first = Consent("g_1", "guest", "v1", NOW)
    await consents.record(first)
    await consents.record(Consent("g_1", "guest", "v1", NOW + timedelta(hours=1)))
    assert await consents.get("g_1", "v1") == first
    assert await consents.get("g_1", "v2") is None
    assert await consents.get("g_2", "v1") is None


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
    await repositories.feedback.save(Feedback("r1", "s", "down", NOW, note="sai điều luật"))
    assert await repositories.feedback.get("r1") == Feedback(
        "r1", "s", "down", NOW, "sai điều luật"
    )
    assert await repositories.feedback.get("missing") is None


async def test_daily_cost_adds_up_per_day_without_losing_concurrent_additions(
    repositories: Repositories,
) -> None:
    costs = repositories.daily_cost
    await asyncio.gather(*(costs.add(DAY, DailyCost(0.5, 2.0)) for _ in range(8)))
    assert await costs.get(DAY) == DailyCost(4.0, 16.0)
    assert await costs.get(date(2026, 12, 10)) == DailyCost()
    assert await costs.add(DAY, DailyCost(1.0, 0.0)) == DailyCost(5.0, 16.0)


async def test_a_run_is_stored_when_it_starts_and_replaced_when_it_ends(
    repositories: Repositories,
) -> None:
    started = RunRecord("r2", "s", "running", 0, 0, 0, NOW)
    finished = RunRecord("r2", "s", "completed", 40, 5, 6, NOW, tool_calls=1)
    await repositories.run_log.record(started)
    assert await repositories.run_log.get("r2") == started
    await repositories.run_log.record(finished)
    assert await repositories.run_log.get("r2") == finished


async def test_cache_tokens_add_up_per_day(repositories: Repositories) -> None:
    costs = repositories.daily_cost
    await costs.add(DAY, DailyCost(cache_hit_tokens=3, cache_miss_tokens=5))
    total = await costs.add(DAY, DailyCost(cache_hit_tokens=1, cache_miss_tokens=2))
    assert total == await costs.get(DAY) == DailyCost(cache_hit_tokens=4, cache_miss_tokens=7)


async def test_a_run_keeps_its_calls_and_timings(repositories: Repositories) -> None:
    timings = RunTimings(40, 5, (PlanRound(10, 2), PlanRound(8)), 7, 30)
    calls = (LlmCall(100, 5, 64), LlmCall(10, 1))
    run = RunRecord(
        "r3",
        "s",
        "completed",
        40,
        110,
        6,
        NOW,
        cache_hit_tokens=64,
        cache_miss_tokens=46,
        llm_calls=calls,
        timings=timings,
    )
    await repositories.run_log.record(run)
    assert await repositories.run_log.get("r3") == run


async def test_a_run_keeps_its_label(repositories: Repositories) -> None:
    await repositories.run_log.record(RunRecord("r1", "s", "completed", 1, 2, 3, NOW))
    await repositories.run_log.record(
        RunRecord("t1", "s", "completed", 1, 2, 3, NOW, label="title")
    )
    first, second = await repositories.run_log.get("r1"), await repositories.run_log.get("t1")
    assert first is not None and second is not None
    assert (first.label, second.label) == ("chat", "title")
