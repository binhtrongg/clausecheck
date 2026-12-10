"""Grade many samples with a few workers, saving each one as soon as it is done.

Nothing about an answer or a judgement is logged: ids and counts only.
"""

import asyncio
import logging
from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import BaseModel

from eval.judge.identity import JudgeIdentity
from eval.judge.llm_judge import JudgeParseError, LLMJudge
from eval.judge.pacing import PacedLLM, Pacer, Quota, WaitLimitReached
from eval.judge.runs import Graded, read_records, record_of
from ports.errors import BudgetExceededError, PortError, ProviderBusyError, RateLimitedError
from ports.judge import JudgeCase
from ports.llm_client import LLMClient

logger = logging.getLogger("eval.judge_pool")


class Failure(BaseModel):
    question_id: str
    provider: str
    model: str
    reason: str


@dataclass(frozen=True)
class Store:
    """The files of one graded report: results, and samples that ended in a judge error."""

    records: Path

    @property
    def failures(self) -> Path:
        return self.records.with_suffix(".failures.jsonl")

    def done(self) -> set[str]:
        return {record.question_id for record in read_records(self.records)}

    def failed(self) -> dict[str, str]:
        """Samples whose last word is a judge error, with its reason."""
        if not self.failures.exists():
            return {}
        lines = self.failures.read_text(encoding="utf-8").splitlines()
        rows = [Failure.model_validate_json(line) for line in lines if line]
        done = self.done()
        return {row.question_id: row.reason for row in rows if row.question_id not in done}

    def append(self, path: Path, row: BaseModel) -> None:
        with path.open("a", encoding="utf-8") as handle:
            handle.write(row.model_dump_json() + "\n")


@dataclass(frozen=True)
class Item:
    store: Store
    run_report: str
    question_id: str
    case: JudgeCase

    @property
    def key(self) -> str:
        return f"{self.run_report}:{self.question_id}"


def pending(items: Sequence[Item], *, failed_only: bool = False) -> list[Item]:
    """What a run still has to do; a sample with a result is never graded again."""
    left = []
    for item in items:
        if item.question_id in item.store.done():
            continue
        if failed_only and item.question_id not in item.store.failed():
            continue
        left.append(item)
    return left


@dataclass
class Outcome:
    graded: int = 0
    errors: int = 0
    stopped: str | None = None


def _reason(error: PortError) -> str:
    """A short cause that cannot carry text of a prompt or reply."""
    if isinstance(error, JudgeParseError):
        return str(error)
    if isinstance(error, RateLimitedError):
        return "rate_limited"
    return "unavailable" if isinstance(error, ProviderBusyError) else "provider_error"


@dataclass
class Pool:
    llm: LLMClient
    judge: JudgeIdentity
    pacer: Pacer
    quota: Quota
    concurrency: int
    outcome: Outcome = field(default_factory=Outcome)

    async def run(self, items: Sequence[Item]) -> Outcome:
        queue = deque(items)
        total, started = len(items), self.pacer.timer.now()
        async with asyncio.TaskGroup() as group:
            for _ in range(min(self.concurrency, total)):
                group.create_task(self._work(queue, total, started))
        return self.outcome

    async def _work(self, queue: deque[Item], total: int, started: float) -> None:
        while queue and self.outcome.stopped is None:
            item = queue.popleft()
            try:
                result = await self._grade(item)
            except (WaitLimitReached, BudgetExceededError) as exc:
                self.outcome.stopped = str(exc)
                return
            self._progress(item, result, total, started)

    async def _grade(self, item: Item) -> str:
        judge = LLMJudge(PacedLLM(self.llm, item.key, self.pacer, self.quota))
        try:
            result = await judge.judge(item.case)
        except PortError as exc:
            failure = Failure(
                question_id=item.question_id,
                provider=self.judge.provider,
                model=self.judge.model,
                reason=_reason(exc),
            )
            item.store.append(item.store.failures, failure)
            self.outcome.errors += 1
            return f"lỗi judge ({failure.reason})"
        graded = Graded(1, item.question_id, item.run_report, self.judge.provider)
        item.store.append(item.store.records, record_of(item.case, result, graded))
        self.outcome.graded += 1
        return "đã chấm"

    def _progress(self, item: Item, result: str, total: int, started: float) -> None:
        finished = self.outcome.graded + self.outcome.errors
        left = (self.pacer.timer.now() - started) / finished * (total - finished)
        logger.info(
            "[%d/%d] %s %s | đã chấm %d, lỗi %d, còn khoảng %.0f phút",
            finished,
            total,
            item.question_id,
            result,
            self.outcome.graded,
            self.outcome.errors,
            left / 60,
        )
