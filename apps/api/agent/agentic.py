"""Agentic search: run the graph, turn its progress into our events, and merge what it found."""

import asyncio
import logging
from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Protocol

from agent.article_links import READ_ADDENDUM
from agent.calc_signal import needs_calculation
from agent.context import SearchContext
from agent.followup import planner_input
from agent.graph import NO_REFERENCES, References, SearchLimits, SearchState, build_search_graph
from agent.no_search import NO_SEARCH_INTENT, OFFTOPIC_ADDENDUM, is_pure_courtesy
from agent.outcome import SearchOutcome, StopReason, ToolRecord, merge_articles
from agent.persona import ARTICLE_HINT_ADDENDUM, with_addenda
from agent.plan_once import PLAN_ONCE_ADDENDUM
from agent.planner_prompt import PlanPromptVersion, plan_prompt
from agent.progress import Expanded, Progress
from agent.search_run import SearchRun
from agent.tools import Tool
from agent.tuning import NO_TUNING, AgentTuning
from events.emitter import RunEmitter
from ports.errors import BudgetExceededError, PortError
from ports.llm_client import ChatMessage, ToolLLMClient
from retrieval.search import RetrievedArticle, Retriever, article_numbers

__all__ = [
    "AgenticSearch",
    "PromptExtras",
    "SearchOutcome",
    "SearchStrategy",
    "StopReason",
    "ToolRecord",
    "merge_articles",
]

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PromptExtras:
    """What the optional flags add to the planner; nothing by default."""

    persona: str | None = None
    offtopic_skip: bool = False
    followup_context: bool = False
    article_hint: bool = False


def _user_texts(question: str, context: SearchContext | None) -> tuple[str, ...]:
    """This message and the user's earlier ones; nothing the assistant said."""
    if context is None:
        return (question,)
    history = (m.content for m in context.history if m.role == "user")
    return (question, *context.recall.questions, *history)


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
        references: References = NO_REFERENCES,
        limit_notice: bool = False,
        reserve_calc_round: bool = False,
        tuning: AgentTuning = NO_TUNING,
    ) -> None:
        self.tuning = tuning
        self.with_calc = with_calc
        self.extras = extras
        self.limits = limits
        self.references = references
        self.limit_notice = limit_notice
        self.reserve_calc_round = reserve_calc_round
        self.prompt_version = prompt_version
        self._graph = build_search_graph(llm, tools, limits, references, tuning)
        self._fallback = fallback
        self._fallback_top_k = fallback_top_k

    async def search(
        self, question: str, emitter: RunEmitter, context: SearchContext | None = None
    ) -> SearchOutcome:
        """`context` decides whether a search may be skipped and what a follow-up refers to."""
        offer = self._may_skip(question, context)
        run = SearchRun(emitter, defer_plan=offer, limit_notice=self.limit_notice)
        if context is not None:
            run.timings = context.timings
        failure = await self._drive(
            self._planner_input(question, context),
            run,
            self._calc_signal(question, context),
            _user_texts(question, context),
            context is not None and bool(context.attachments),
        )
        articles = merge_articles([result.articles for result in run.found])
        # References come after what was searched for, and only if no search returned them.
        known = {article.article_no for article in articles}
        articles += [a for a in run.expanded if a.article_no not in known]
        # A count only, to learn how often the later search calls are used.
        logger.info("search calls: %d of %d", run.search_count, self.limits.max_tool_calls)
        use_fallback = not articles and failure is not None
        if use_fallback:
            articles = await self._search_directly(question, emitter)
            await self._expand_directly(articles, run)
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
            expanded=tuple(a.article_no for a in run.expanded),
            search_limit_reached=run.search_count >= self.limits.max_tool_calls,
        )
        logger.info(
            "search stopped: reason=%s search_limit_reached=%s",
            outcome.stop_reason,
            outcome.search_limit_reached,
        )
        if run.calc_round_calls is not None:
            # Counts only: how often the kept round is needed, and what ended the loop.
            logger.info(
                "calc round used: calls=%d stop_reason=%s",
                run.calc_round_calls,
                outcome.stop_reason,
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

    def _calc_signal(self, question: str, context: SearchContext | None) -> bool:
        """Whether the question looks like it asks for a calculation."""
        recalled = self.extras.followup_context and context is not None
        earlier = context.recall.questions if recalled and context else ()
        return needs_calculation(question, earlier)

    def _planner_input(self, question: str, context: SearchContext | None) -> str:
        if not self.extras.followup_context or context is None:
            return question
        return planner_input(question, context.recall)

    def _system_prompt(self, may_skip: bool) -> str:
        prompt = plan_prompt(
            self.prompt_version,
            self.limits.max_tool_calls,
            self.with_calc,
            self.limits.max_calc_calls,
        )
        addenda: list[str] = []
        if may_skip:
            addenda += [self.extras.persona] if self.extras.persona else []
            addenda.append(OFFTOPIC_ADDENDUM)
        if self.references.links is not None:
            addenda.append(READ_ADDENDUM.format(max_calls=self.limits.max_read_calls))
        if self.extras.article_hint:
            addenda.append(ARTICLE_HINT_ADDENDUM)
        if self.tuning.plan_once:
            addenda.append(PLAN_ONCE_ADDENDUM)
        return with_addenda(prompt, *addenda)

    async def _drive(
        self,
        question: str,
        run: SearchRun,
        calc_signal: bool,
        user_texts: tuple[str, ...],
        attachment: bool,
    ) -> StopReason | None:
        """Consume the graph's stream; return why it was cut short, if it was."""
        prompt = self._system_prompt(run.defer_plan)
        state = SearchState(
            messages=[
                ChatMessage(role="system", content=prompt),
                ChatMessage(role="user", content=question),
            ],
            pending=(),
            calls_used=0,
            calc_used=0,
            article_reads=0,
            tool_rounds=0,
            progressed=True,
            planner_tokens=0,
            offer_no_search=run.defer_plan,
            offer_calc=calc_signal or not self.tuning.calc_schema_on_demand,
            searched=(),
            expanded=(),
            linked=(),
            reads=(),
            discounted_tokens=0,
            reserve_calc=self.reserve_calc_round and calc_signal,
            found=(),
            user_texts=user_texts,
            timings=run.timings,
            first_round_searches=0,
            planning_calls=0,
            first_round_articles=0,
            has_attachment=attachment,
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

    def _finished_because(self, run: SearchRun) -> StopReason:
        """The token budget first: it ends the loop even with search calls left."""
        charged = run.input_tokens + run.output_tokens - run.discounted_tokens
        if charged - run.calc_round_tokens >= self.limits.max_planner_tokens:
            return "token_budget"
        if run.search_count >= self.limits.max_tool_calls:
            return "tool_limit"
        cap = self.tuning.max_tool_rounds
        if cap is not None and run.tool_rounds >= cap:
            return "round_cap"
        return "enough"

    async def _search_directly(self, question: str, emitter: RunEmitter) -> list[RetrievedArticle]:
        async with emitter.step("search_direct") as block_id:
            articles = await self._fallback.search(question, self._fallback_top_k)
            await emitter.end_step(block_id, articles=article_numbers(articles))
        return articles

    async def _expand_directly(self, articles: list[RetrievedArticle], run: SearchRun) -> None:
        """The fallback is a search too, so its references are fetched the same way."""
        if self.references.xref is None:
            return
        numbers = article_numbers(articles)
        if extra := self.references.xref.expand(numbers, set(numbers)):
            await run.handle(Expanded(extra))
            articles.extend(extra)
