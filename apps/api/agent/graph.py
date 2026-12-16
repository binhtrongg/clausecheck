"""The search graph: plan, run the tools it asked for, and plan again while calls remain.

LangGraph only orchestrates. Retrieval is done by our tools, and nodes report their steps as
`agent.progress` values through the custom stream.
"""

import logging
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from agent.act_round import ActRound, ActSettings
from agent.article_links import ArticleLinks
from agent.calc.tools import CalcTool
from agent.calc_step import CalcStep
from agent.no_search import NO_SEARCH_NAME, NO_SEARCH_SPEC, split_no_search
from agent.plan_once import PLAN_ONCE_ROUNDS, FirstRound, needs_second_round
from agent.planner_budget import PlannerBudget
from agent.progress import PlanFinished, PlanStarted
from agent.resent import REPEATS_MESSAGE
from agent.search_state import SearchLimits, SearchState
from agent.tool_read import ToolRead, repeats_in
from agent.tools import Tool, ToolContext
from agent.tuning import NO_TUNING, AgentTuning
from agent.xref import CrossReferences
from ports.llm_client import ChatMessage, LLMResponse, ToolCall, ToolLLMClient, ToolSpec

__all__ = ["References", "SearchGraph", "SearchLimits", "SearchState", "build_search_graph"]

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class References:
    """How references between articles are followed: fetched for the planner, named to it so
    that it can choose, or neither."""

    xref: CrossReferences | None = None
    links: ArticleLinks | None = None


NO_REFERENCES = References()


SearchGraph = CompiledStateGraph[SearchState, None, SearchState, SearchState]


class _Nodes:
    def __init__(
        self,
        llm: ToolLLMClient,
        tools: Mapping[str, Tool],
        limits: SearchLimits,
        references: References,
        tuning: AgentTuning,
    ) -> None:
        self._llm = llm
        self._tuning = tuning
        self._xref = references.xref
        self._tools = tools
        self._limits = limits
        self._has_calc = any(isinstance(tool, CalcTool) for tool in tools.values())
        self._plan_once = tuning.plan_once
        self._budget = None
        if references != NO_REFERENCES:
            self._budget = PlannerBudget(
                limits.max_planner_tokens,
                limits.chars_per_token,
                keep_latest=references.links is not None,
                dedupe=tuning.dedupe_resent_articles,
            )
        self._act_settings = ActSettings(
            tools,
            limits.max_tool_calls,
            limits.max_calc_calls,
            limits.max_read_calls,
            limits.preview_chars,
            references.xref,
            references.links,
            dedupe=tuning.dedupe_resent_articles,
            parallel=tuning.parallel_tools,
        )

    def _offered(self, state: SearchState, evaluating: bool) -> tuple[list[ToolSpec], bool]:
        """The tools of this round, and whether it may end the turn without a search."""
        specs = [
            tool.spec
            for tool in self._tools.values()
            if state["offer_calc"] or not isinstance(tool, CalcTool)
        ]
        may_skip = state["offer_no_search"] and not evaluating
        if may_skip or (state["offer_no_search"] and self._tuning.stable_tool_list):
            specs.append(NO_SEARCH_SPEC)
        return specs, may_skip

    def _asked(
        self, response: LLMResponse, may_skip: bool
    ) -> tuple[tuple[ToolCall, ...], str | None]:
        """The calls to run, and the reply that ends the turn instead."""
        if may_skip:
            calls, reply = split_no_search(response.tool_calls)
            return (response.tool_calls if calls is None else calls), reply
        # Offered only to keep the tool list stable: asked for now, it means "nothing more".
        kept = response.tool_calls
        if self._tuning.stable_tool_list:
            kept = tuple(call for call in kept if call.name != NO_SEARCH_NAME)
        return kept, None

    async def plan(self, state: SearchState) -> SearchState:
        write = get_stream_writer()
        evaluating = any(message.role == "tool" for message in state["messages"])
        write(PlanStarted(evaluating))
        specs, may_skip = self._offered(state, evaluating)
        messages, reads = self._fitted(state, specs)
        if evaluating:
            found = repeats_in(messages, reads)
            logger.info(
                REPEATS_MESSAGE,
                found.same_round_articles,
                found.same_round_chars,
                found.earlier_rounds_articles,
                found.earlier_rounds_chars,
            )
        llm = (self._tuning.later_rounds_llm if evaluating else None) or self._llm
        with state["timings"].planning():
            response = await llm.choose_tools(messages, specs)
        discount = self._budget.fetched_tokens(reads) if self._budget else 0
        calls, reply = self._asked(response, may_skip)
        write(
            PlanFinished(
                len(calls),
                response.input_tokens,
                response.output_tokens,
                evaluating,
                reply=reply,
                out_of_searches=any(self._out_of_calls(state, call) for call in calls),
                discounted_tokens=discount,
            )
        )
        # The planner's own text is never shown or kept for the answer.
        asked = ChatMessage(role="assistant", content="", tool_calls=calls)
        planned = state.copy()
        planned["messages"] = [*messages, asked]
        planned["pending"] = calls
        planned["progressed"] = True
        planned["planner_tokens"] += response.input_tokens + response.output_tokens
        planned["reads"] = reads
        planned["planning_calls"] = state["planning_calls"] + 1
        planned["discounted_tokens"] += discount
        return planned

    def _fitted(
        self, state: SearchState, specs: list[ToolSpec]
    ) -> tuple[list[ChatMessage], tuple[ToolRead, ...]]:
        if self._budget is None:
            return state["messages"], state["reads"]
        return self._budget.fit(
            state["messages"],
            specs,
            state["reads"],
            state["planner_tokens"],
            self._xref.citations(state["searched"]) if self._xref else {},
        )

    def _is_calc(self, call: ToolCall) -> bool:
        return self._act_settings.is_calc(call)

    def _out_of_calls(self, state: SearchState, call: ToolCall) -> bool:
        """Whether a search or a read that was asked for will be dropped."""
        if self._is_calc(call):
            return False
        if self._act_settings.is_read(call):
            return state["article_reads"] >= self._limits.max_read_calls
        return state["calls_used"] >= self._limits.max_tool_calls

    async def act(self, state: SearchState) -> SearchState:
        done = ActRound(
            self._act_settings,
            messages=list(state["messages"]),
            searches=state["calls_used"],
            calcs=state["calc_used"],
            article_reads=state["article_reads"],
            searched=state["searched"],
            expanded=state["expanded"],
            linked=state["linked"],
            reads=state["reads"],
            found=state["found"],
            context=ToolContext(user_texts=state["user_texts"]),
        )
        with state["timings"].acting():
            await done.run(state["pending"])
        acted = state.copy()
        acted["messages"] = done.messages
        acted["pending"] = ()
        acted["calls_used"] = done.searches
        acted["calc_used"] = done.calcs
        acted["article_reads"] = done.article_reads
        acted["progressed"] = done.progressed
        acted["tool_rounds"] += int(done.progressed)
        acted["searched"] = done.searched
        acted["expanded"] = done.expanded
        acted["linked"] = done.linked
        acted["reads"] = done.reads
        acted["found"] = done.found
        if state["tool_rounds"] == 0:
            # Found only grows, so what this round added is the rest of the tuple.
            acted["first_round_searches"] = done.searches - state["calls_used"]
            acted["first_round_articles"] = len(done.found) - len(state["found"])
        return acted

    async def calc_round(self, state: SearchState) -> SearchState:
        llm = self._tuning.calc_llm or self._llm
        tolerate = self._tuning.tolerate_truncated_calc
        step = CalcStep(llm, self._tools, self._limits, tolerate_truncated=tolerate)
        await step.run(state)
        return state

    def after_plan(self, state: SearchState) -> Literal["act", "calc_round", "__end__"]:
        return "act" if state["pending"] else self._end(state)

    def after_act(self, state: SearchState) -> Literal["plan", "calc_round", "__end__"]:
        searches_spent = state["calls_used"] >= self._limits.max_tool_calls
        calcs_spent = state["calc_used"] >= self._limits.max_calc_calls or not self._has_calc
        finished = (
            (searches_spent and calcs_spent and not self._can_still_read(state))
            or not state["progressed"]
            or self._out_of_tokens(state)
            or self._out_of_rounds(state)
            or self._plan_once_done(state)
        )
        return self._end(state) if finished else "plan"

    def _plan_once_done(self, state: SearchState) -> bool:
        """With plan_once the loop stops after round one, unless the rule asks for round two."""
        if not self._plan_once:
            return False
        first = FirstRound(
            state["first_round_searches"], state["first_round_articles"], state["has_attachment"]
        )
        return state["tool_rounds"] >= PLAN_ONCE_ROUNDS or not needs_second_round(first)

    def _can_still_read(self, state: SearchState) -> bool:
        """A read is left and a named article has not been read: the last search may need it."""
        return state["article_reads"] < self._limits.max_read_calls and bool(
            set(state["linked"]) - set(state["searched"])
        )

    def _out_of_tokens(self, state: SearchState) -> bool:
        # Fetched articles must not be what stops a later round, so they are left out.
        charged = state["planner_tokens"] - state["discounted_tokens"]
        return charged >= self._limits.max_planner_tokens

    def _out_of_rounds(self, state: SearchState) -> bool:
        cap = self._tuning.max_tool_rounds
        return cap is not None and state["tool_rounds"] >= cap

    def _end(self, state: SearchState) -> Literal["calc_round", "__end__"]:
        """The calculators' own round, when a limit ends the loop before any of them ran."""
        # With plan_once the two planning calls are the whole budget, a calculator round too.
        if self._plan_once and state["planning_calls"] >= PLAN_ONCE_ROUNDS:
            return "__end__"
        capped = (
            state["calls_used"] >= self._limits.max_tool_calls
            or self._out_of_tokens(state)
            or self._out_of_rounds(state)
            # With plan_once a calculation the planner did not ask for gets its own round here.
            or self._plan_once
        )
        owed = state["reserve_calc"] and self._has_calc and state["calc_used"] == 0
        return "calc_round" if owed and capped else "__end__"


def build_search_graph(
    llm: ToolLLMClient,
    tools: Mapping[str, Tool],
    limits: SearchLimits,
    references: References = NO_REFERENCES,
    tuning: AgentTuning = NO_TUNING,
) -> SearchGraph:
    nodes = _Nodes(llm, tools, limits, references, tuning)
    graph: StateGraph[SearchState, None, SearchState, SearchState] = StateGraph(SearchState)
    graph.add_node("plan", nodes.plan)
    graph.add_node("act", nodes.act)
    graph.add_edge(START, "plan")
    graph.add_node("calc_round", nodes.calc_round)
    graph.add_conditional_edges("plan", nodes.after_plan, ["act", "calc_round", END])
    graph.add_conditional_edges("act", nodes.after_act, ["plan", "calc_round", END])
    graph.add_edge("calc_round", END)
    return graph.compile()
