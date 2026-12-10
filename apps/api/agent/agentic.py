"""Agentic search: run the graph, turn its progress into our events, and merge what it found."""

import asyncio
import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from itertools import zip_longest
from typing import Literal, Protocol

from agent.context import SearchContext
from agent.followup import planner_input
from agent.graph import SearchLimits, SearchState, build_search_graph
from agent.no_search import NO_SEARCH_INTENT, OFFTOPIC_ADDENDUM, is_pure_courtesy
from agent.persona import with_addenda
from agent.planner_prompt import PlanPromptVersion, plan_prompt
from agent.progress import PlanFinished, PlanStarted, Progress, ToolFinished, ToolStarted
from agent.tools import Tool, ToolName, step_name
from events.emitter import RunEmitter
from events.step_labels import StepName, evaluate_detail, plan_detail
from ports.errors import BudgetExceededError, PortError
from ports.llm_client import ChatMessage, ToolLLMClient
from retrieval.search import RetrievedArticle, Retriever, article_numbers

logger = logging.getLogger(__name__)

StopReason = Literal["enough", "tool_limit", "token_budget", "time_budget", "planner_error"]


@dataclass(frozen=True)
class ToolRecord:
    name: ToolName
    argument: str
    articles: tuple[int, ...]


@dataclass(frozen=True)
class SearchOutcome:
    articles: tuple[RetrievedArticle, ...]
    tool_calls: tuple[ToolRecord, ...]
    planner_calls: int
    input_tokens: int
    output_tokens: int
    stop_reason: StopReason
    # Texts of the calculators' results, which the answer must use as they are.
    calculations: tuple[str, ...] = ()
    # What the planner took the question to be; None for the tool-calling loop.
    intent: str | None = None
    # Set when nothing was found because the search was cut short: dense search was used.
    used_fallback: bool = False
    # Set when no search was needed: this is the whole answer.
    reply: str | None = None


@dataclass(frozen=True)
class PromptExtras:
    """What the optional flags add to the planner; nothing by default."""

    persona: str | None = None
    offtopic_skip: bool = False
    followup_context: bool = False


@dataclass
class _Run:
    """Collects one run, so that what was found survives a timeout or a planner failure."""

    emitter: RunEmitter
    # True while the turn may need no search: the first step is shown only once it does.
    defer_plan: bool = False
    reply: str | None = None
    found: list[ToolFinished] = field(default_factory=list)
    planner_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    open_block: str | None = None

    async def handle(self, progress: Progress) -> None:
        match progress:
            case PlanStarted(evaluating=evaluating):
                if evaluating or not self.defer_plan:
                    await self._open("evaluate" if evaluating else "plan")
            case PlanFinished():
                self.planner_calls += 1
                self.input_tokens += progress.input_tokens
                self.output_tokens += progress.output_tokens
                if progress.reply is not None:
                    self.reply = progress.reply
                    return
                if self.defer_plan and not progress.evaluating:
                    await self._open("plan")
                asked = progress.tool_calls
                detail = evaluate_detail(bool(asked)) if progress.evaluating else plan_detail(asked)
                await self._close(detail=detail)
            case ToolStarted(request=request):
                await self._open(step_name(request.name), request.subject)
            case ToolFinished():
                self.found.append(progress)
                articles = None if progress.calculation else article_numbers(progress.articles)
                await self._close(articles=articles)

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


def merge_articles(results: Sequence[Sequence[RetrievedArticle]]) -> list[RetrievedArticle]:
    """The union of all calls: every call's first article, then every second one, and so on."""
    merged: dict[int, RetrievedArticle] = {}
    for rank in zip_longest(*results):
        for article in rank:
            if article is None:
                continue
            known = merged.get(article.article_no)
            if known is None:
                merged[article.article_no] = article
                continue
            chunks = {c.chunk_id: c for c in (*known.chunks, *article.chunks)}
            merged[article.article_no] = RetrievedArticle(
                article.article_no, max(known.score, article.score), tuple(chunks.values())
            )
    return list(merged.values())


class SearchStrategy(Protocol):
    """What the answer pipeline needs of a search: the tool loop and the planner both fit."""

    async def search(
        self, question: str, emitter: RunEmitter, context: SearchContext | None = None
    ) -> SearchOutcome: ...


class AgenticSearch:
    def __init__(
        self,
        llm: ToolLLMClient,
        tools: Mapping[str, Tool],
        fallback: Retriever,
        *,
        fallback_top_k: int,
        limits: SearchLimits,
        prompt_version: PlanPromptVersion = "plan-v0",
        with_calc: bool = False,
        extras: PromptExtras = PromptExtras(),
    ) -> None:
        self.with_calc = with_calc
        self.extras = extras
        self.limits = limits
        self.prompt_version = prompt_version
        self._graph = build_search_graph(llm, tools, limits)
        self._fallback = fallback
        self._fallback_top_k = fallback_top_k

    async def search(
        self, question: str, emitter: RunEmitter, context: SearchContext | None = None
    ) -> SearchOutcome:
        """`context` decides whether a search may be skipped and what a follow-up refers to."""
        offer = self._may_skip(question, context)
        run = _Run(emitter, defer_plan=offer)
        failure = await self._drive(self._planner_input(question, context), run)
        articles = merge_articles([result.articles for result in run.found])
        use_fallback = not articles and failure is not None
        if use_fallback:
            articles = await self._search_directly(question, emitter)
        outcome = SearchOutcome(
            articles=tuple(articles),
            tool_calls=tuple(
                ToolRecord(
                    r.request.name,
                    r.request.argument,
                    tuple(a.article_no for a in r.articles),
                )
                for r in run.found
            ),
            planner_calls=run.planner_calls,
            input_tokens=run.input_tokens,
            output_tokens=run.output_tokens,
            stop_reason=failure or self._finished_because(run),
            calculations=tuple(r.calculation for r in run.found if r.calculation),
            used_fallback=use_fallback,
        )
        if run.reply is None:
            return outcome
        logger.info("no_search_needed: answered without a search")
        return replace(outcome, intent=NO_SEARCH_INTENT, reply=run.reply)

    def _may_skip(self, question: str, context: SearchContext | None) -> bool:
        if not self.extras.offtopic_skip:
            return False
        if context is None:
            return True
        # With a file attached the message is about the file.
        if context.attachments:
            return False
        # In a conversation a short follow-up reads like small talk, and the planner does not
        # see what came before it: only a bare courtesy may skip the search there.
        return not context.history or is_pure_courtesy(question)

    def _planner_input(self, question: str, context: SearchContext | None) -> str:
        if not self.extras.followup_context or context is None:
            return question
        return planner_input(question, context.recall)

    async def _drive(self, question: str, run: _Run) -> StopReason | None:
        """Consume the graph's stream; return why it was cut short, if it was."""
        prompt = plan_prompt(
            self.prompt_version,
            self.limits.max_tool_calls,
            self.with_calc,
            self.limits.max_calc_calls,
        )
        if run.defer_plan:
            persona = (self.extras.persona,) if self.extras.persona else ()
            prompt = with_addenda(prompt, *persona, OFFTOPIC_ADDENDUM)
        state = SearchState(
            messages=[
                ChatMessage(role="system", content=prompt),
                ChatMessage(role="user", content=question),
            ],
            pending=(),
            calls_used=0,
            calc_used=0,
            progressed=True,
            planner_tokens=0,
            offer_no_search=run.defer_plan,
        )
        try:
            async with asyncio.timeout(self.limits.max_seconds):
                async for item in self._graph.astream(state, stream_mode="custom"):
                    if not isinstance(item, Progress):
                        raise TypeError(f"unknown progress: {type(item).__name__}")
                    await run.handle(item)
        except TimeoutError:
            logger.warning("search stopped: time budget of %.0f s", self.limits.max_seconds)
            return "time_budget"
        except BudgetExceededError:
            raise
        except PortError as exc:
            logger.error("search stopped: %s", exc)
            return "planner_error"
        finally:
            await run.abandon()
        return None

    def _finished_because(self, run: _Run) -> StopReason:
        searches = sum(1 for done in run.found if done.calculation is None)
        if searches >= self.limits.max_tool_calls:
            return "tool_limit"
        if run.input_tokens + run.output_tokens >= self.limits.max_planner_tokens:
            return "token_budget"
        return "enough"

    async def _search_directly(self, question: str, emitter: RunEmitter) -> list[RetrievedArticle]:
        async with emitter.step("search_direct") as block_id:
            articles = await self._fallback.search(question, self._fallback_top_k)
            await emitter.end_step(block_id, articles=article_numbers(articles))
        return articles
