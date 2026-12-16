"""Collects one run of the search graph and reports its steps as events."""

from collections.abc import Sequence
from dataclasses import dataclass, field

from agent.progress import (
    CalcRoundFinished,
    Expanded,
    PlanFinished,
    PlanStarted,
    Progress,
    ToolFinished,
    ToolStarted,
)
from agent.timings import StageTimings
from agent.tools import READ_NAME, step_name
from events.emitter import RunEmitter
from events.step_labels import OUT_OF_SEARCHES_DETAIL, StepName, evaluate_detail, plan_detail
from retrieval.search import RetrievedArticle, article_numbers


@dataclass
class SearchRun:
    """Collects one run, so that what was found survives a timeout or a planner failure."""

    emitter: RunEmitter
    # True while the turn may need no search: the first step is shown only once it does.
    defer_plan: bool = False
    # Say so when the planner wants to search and cannot, in place of "cần tra thêm".
    limit_notice: bool = False
    # Articles fetched as references of what was found, in the order they came.
    expanded: list[RetrievedArticle] = field(default_factory=list)
    reply: str | None = None
    found: list[ToolFinished] = field(default_factory=list)
    planner_calls: int = 0
    # Planning rounds that asked for a tool.
    tool_rounds: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    discounted_tokens: int = 0
    open_block: str | None = None
    # Calculator calls asked for in the round kept for them; None when there was no such round.
    calc_round_calls: int | None = None
    # Tokens of that round, which the planner's token budget does not cover.
    calc_round_tokens: int = 0
    timings: StageTimings = field(default_factory=StageTimings)

    @property
    def search_count(self) -> int:
        """Calls that count against the search limit: not calculations, not read_articles."""
        return sum(
            1 for done in self.found if done.calculation is None and done.request.name != READ_NAME
        )

    async def handle(self, progress: Progress) -> None:
        match progress:
            case PlanStarted(evaluating=evaluating):
                if evaluating or not self.defer_plan:
                    await self._open("evaluate" if evaluating else "plan")
            case PlanFinished():
                self.planner_calls += 1
                self.input_tokens += progress.input_tokens
                self.output_tokens += progress.output_tokens
                self.discounted_tokens += progress.discounted_tokens
                if progress.reply is not None:
                    self.reply = progress.reply
                    return
                if self.defer_plan and not progress.evaluating:
                    await self._open("plan")
                asked = progress.tool_calls
                self.tool_rounds += int(asked > 0)
                await self._close(detail=self._planned_detail(progress, asked))
            case ToolStarted(request=request):
                await self._open(step_name(request.name), request.subject)
            case ToolFinished():
                self.found.append(progress)
                articles = None if progress.calculation else article_numbers(progress.articles)
                await self._close(articles=articles)
            case CalcRoundFinished():
                self.planner_calls += 1
                self.input_tokens += progress.input_tokens
                self.output_tokens += progress.output_tokens
                self.calc_round_calls = progress.calls
                self.calc_round_tokens = progress.input_tokens + progress.output_tokens
            case Expanded(articles=extra):
                self.expanded.extend(extra)
                numbers = article_numbers(extra)
                await self._open("xref", ", ".join(f"Điều {number}" for number in numbers))
                await self._close(articles=numbers)

    def _planned_detail(self, progress: PlanFinished, asked: int) -> str:
        if not progress.evaluating:
            return plan_detail(asked)
        if self.limit_notice and progress.out_of_searches:
            return OUT_OF_SEARCHES_DETAIL
        return evaluate_detail(bool(asked))

    async def _open(self, step: StepName, subject: str | None = None) -> None:
        self.open_block = await self.emitter.begin_step(step, subject)

    async def _close(
        self, *, detail: str | None = None, articles: Sequence[int] | None = None
    ) -> None:
        if self.open_block is None:
            return
        await self.emitter.end_step(self.open_block, articles=articles, detail=detail)
        await self.emitter.close_block(self.open_block)
        self.open_block = None

    async def abandon(self) -> None:
        """Close a step that was interrupted: every block_start needs a block_stop."""
        if self.open_block is not None:
            await self.emitter.end_step(self.open_block, status="error")
            await self.emitter.close_block(self.open_block)
            self.open_block = None
