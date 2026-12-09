"""The scripted runs of the mock chat, picked by the question text."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Literal

from contract.models import Citation
from events.emitter import RunEmitter
from events.schema import (
    ArgsDelta,
    CitationBlock,
    StatusDelta,
    StepBlock,
    SubagentBlock,
    TextBlock,
    TextDelta,
    ToolCallBlock,
    Usage,
)

LAW_ID = "lao-dong-2019"
ANSWER = ("Đây là câu trả lời giả để dựng giao diện. ", "Thời gian thử việc xem [Điều 25].")
LONG_PARTS = 12


@dataclass(frozen=True)
class Outcome:
    """What a run leaves in the conversation."""

    content: str
    status: Literal["complete", "partial", "error"] = "complete"
    citations: tuple[Citation, ...] = ()


@dataclass
class Run:
    emitter: RunEmitter
    remaining: int  # questions left; scenarios charge and refund it
    parts: list[str] = field(default_factory=list)

    async def charge(self) -> None:
        self.remaining = max(self.remaining - 1, 0)
        await self.emitter.quota_update(self.remaining)

    async def refund(self) -> None:
        self.remaining += 1
        await self.emitter.quota_update(self.remaining)

    async def search(self) -> None:
        step = StepBlock(kind="search_law", label="Đang tìm điều luật")
        async with self.emitter.block(step) as block_id:
            await self.emitter.delta(block_id, StatusDelta(text="tìm được 1 điều"))

    async def write(self, parts: tuple[str, ...]) -> None:
        async with self.emitter.block(TextBlock()) as block_id:
            for part in parts:
                await self.emitter.delta(block_id, TextDelta(text=part))
        self.parts.extend(parts)

    async def finish(self) -> Outcome:
        citation = Citation(law_id=LAW_ID, article_no=25, clause_no=None)
        async with self.emitter.block(CitationBlock(law_id=LAW_ID, article_no=25)):
            pass
        await self.emitter.run_stop(Usage(input_tokens=100, output_tokens=40))
        return Outcome("".join(self.parts), citations=(citation,))


async def answer(run: Run) -> Outcome:
    await run.charge()
    await run.search()
    await run.write(ANSWER)
    return await run.finish()


async def tools(run: Run) -> Outcome:
    await run.charge()
    emitter = run.emitter
    async with emitter.block(SubagentBlock(label="Đang kiểm tra điều khoản thử việc")) as agent:
        call = ToolCallBlock(kind="get_article", label="Đọc Điều 25")
        async with emitter.block(call, parent_id=agent) as block_id:
            await emitter.delta(block_id, ArgsDelta(text='{"article_no": 25}'))
            await emitter.delta(block_id, StatusDelta(text="đã đọc Điều 25"))
    await run.write(ANSWER)
    return await run.finish()


async def long(run: Run) -> Outcome:
    await run.charge()
    await run.search()
    await run.write(tuple(f"Đoạn {number}. " for number in range(1, LONG_PARTS + 1)))
    return await run.finish()


async def upstream_error(run: Run) -> Outcome:
    """Fails after some text: the question is refunded and the text is kept."""
    await run.charge()
    await run.search()
    await run.write(ANSWER[:1])
    await run.refund()
    await run.emitter.error("upstream_error", retryable=True)
    return Outcome("".join(run.parts), status="partial")


async def budget_exceeded(run: Run) -> Outcome:
    await run.charge()
    await run.refund()
    await run.emitter.error("budget_exceeded", retryable=False)
    return Outcome("", status="error")


async def quota_exceeded(run: Run) -> Outcome:
    await run.emitter.error("quota_exceeded", retryable=False)
    return Outcome("", status="error")


async def input_blocked(run: Run) -> Outcome:
    """A blocked question is still charged, and the guard reports its decision as a step."""
    await run.charge()
    step = StepBlock(kind="guard", label="Đang kiểm tra câu hỏi")
    async with run.emitter.block(step) as block_id:
        await run.emitter.delta(block_id, StatusDelta(text="câu hỏi bị chặn"))
    await run.emitter.error("input_blocked", retryable=False)
    return Outcome("", status="error")


Scenario = Callable[[Run], Awaitable[Outcome]]

# question -> scenario; any other question gets `answer`.
SCENARIOS: dict[str, Scenario] = {
    "mock:answer": answer,
    "mock:tools": tools,
    "mock:long": long,
    "mock:upstream": upstream_error,
    "mock:budget": budget_exceeded,
    "mock:quota": quota_exceeded,
    "mock:blocked": input_blocked,
}
# Runs rejected before the agent starts: nothing is stored.
REJECTED = (quota_exceeded, input_blocked)
