"""The search graph: plan, run the tools it asked for, and plan again while calls remain.

LangGraph only orchestrates. Retrieval is done by our tools, and nodes report their steps as
`agent.progress` values through the custom stream.
"""

import logging
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal, TypedDict

from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from agent.act_round import ActRound, ActSettings, parse_call, run_tool
from agent.article_links import ArticleLinks
from agent.calc.tools import CalcTool
from agent.calc_round import calc_round_messages
from agent.no_search import NO_SEARCH_SPEC, split_no_search
from agent.planner_budget import PlannerBudget, ToolRead
from agent.progress import CalcRoundFinished, PlanFinished, PlanStarted
from agent.timings import StageTimings
from agent.tools import Tool, ToolContext
from agent.xref import CrossReferences
from ports.llm_client import ChatMessage, ToolCall, ToolLLMClient, ToolSpec
from retrieval.search import RetrievedArticle

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SearchLimits:
    max_tool_calls: int = 3
    # The calculators have a budget of their own, so that a calculation never costs a search.
    max_calc_calls: int = 2
    # read_articles calls, apart from both.
    max_read_calls: int = 3
    # Planner input and output tokens together; no new planning round once reached.
    max_planner_tokens: int = 30_000
    max_seconds: float = 60.0
    # Characters of each article the planner reads. The answer step gets the full chunks.
    preview_chars: int = 1500
    # To estimate what a planning call will send; used only when references are fetched.
    chars_per_token: float = 2.3


@dataclass(frozen=True)
class References:
    """How references between articles are followed: fetched for the planner, named to it so
    that it can choose, or neither."""

    xref: CrossReferences | None = None
    links: ArticleLinks | None = None


NO_REFERENCES = References()


class SearchState(TypedDict):
    messages: list[ChatMessage]
    pending: tuple[ToolCall, ...]
    calls_used: int
    calc_used: int
    article_reads: int
    # False when a round did nothing (every call was refused), so that the loop can end.
    progressed: bool
    planner_tokens: int
    # Whether the first round may end the turn without a search.
    offer_no_search: bool
    # Articles that searches and reads returned, and those fetched as their references.
    searched: tuple[int, ...]
    expanded: tuple[int, ...]
    # Articles named to the planner as references of a search result.
    linked: tuple[int, ...]
    # The results the planner may be given less of, and what fetched articles have cost it.
    reads: tuple[ToolRead, ...]
    discounted_tokens: int
    # Whether a round is kept for the calculators should the searches or the tokens run out,
    # and what has been found, which that round is told about.
    reserve_calc: bool
    found: tuple[RetrievedArticle, ...]
    # What the user wrote, which a calculator checks its values against.
    user_texts: tuple[str, ...]
    timings: StageTimings


SearchGraph = CompiledStateGraph[SearchState, None, SearchState, SearchState]


class _Nodes:
    def __init__(
        self,
        llm: ToolLLMClient,
        tools: Mapping[str, Tool],
        limits: SearchLimits,
        references: References,
    ) -> None:
        self._llm = llm
        self._xref = references.xref
        self._tools = tools
        self._limits = limits
        self._has_calc = any(isinstance(tool, CalcTool) for tool in tools.values())
        self._budget = None
        if references != NO_REFERENCES:
            self._budget = PlannerBudget(
                limits.max_planner_tokens,
                limits.chars_per_token,
                keep_latest=references.links is not None,
            )
        self._act_settings = ActSettings(
            tools,
            limits.max_tool_calls,
            limits.max_calc_calls,
            limits.max_read_calls,
            limits.preview_chars,
            references.xref,
            references.links,
        )

    async def plan(self, state: SearchState) -> SearchState:
        write = get_stream_writer()
        evaluating = any(message.role == "tool" for message in state["messages"])
        write(PlanStarted(evaluating))
        specs = [tool.spec for tool in self._tools.values()]
        offered = state["offer_no_search"] and not evaluating
        if offered:
            specs.append(NO_SEARCH_SPEC)
        messages, reads = self._fitted(state, specs)
        with state["timings"].planning():
            response = await self._llm.choose_tools(messages, specs)
        discount = self._budget.fetched_tokens(reads) if self._budget else 0
        calls, reply = split_no_search(response.tool_calls) if offered else (None, None)
        calls = response.tool_calls if calls is None else calls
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
            for call in state["pending"]:
                await done.handle(call)
        acted = state.copy()
        acted["messages"] = done.messages
        acted["pending"] = ()
        acted["calls_used"] = done.searches
        acted["calc_used"] = done.calcs
        acted["article_reads"] = done.article_reads
        acted["progressed"] = done.progressed
        acted["searched"] = done.searched
        acted["expanded"] = done.expanded
        acted["linked"] = done.linked
        acted["reads"] = done.reads
        acted["found"] = done.found
        return acted

    async def calc_round(self, state: SearchState) -> SearchState:
        """One call that offers only the calculators, outside the search and token budgets.

        Its cost still counts: the client meters every call. It leads nowhere but the end.
        """
        specs = [tool.spec for tool in self._tools.values() if isinstance(tool, CalcTool)]
        question = state["messages"][1].content
        messages = calc_round_messages(
            question, state["found"], specs, self._limits.chars_per_token
        )
        with state["timings"].planning():
            response = await self._llm.choose_tools(messages, specs)
        calls = tuple(c for c in response.tool_calls if self._is_calc(c))
        calls = calls[: self._limits.max_calc_calls]
        write = get_stream_writer()
        write(CalcRoundFinished(len(calls), response.input_tokens, response.output_tokens))
        with state["timings"].acting():
            for call in calls:
                if parsed := parse_call(self._tools, call):
                    await run_tool(*parsed, ToolContext(user_texts=state["user_texts"]))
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
        )
        return self._end(state) if finished else "plan"

    def _can_still_read(self, state: SearchState) -> bool:
        """A read is left and a named article has not been read: the last search may need it."""
        return state["article_reads"] < self._limits.max_read_calls and bool(
            set(state["linked"]) - set(state["searched"])
        )

    def _out_of_tokens(self, state: SearchState) -> bool:
        # Fetched articles must not be what stops a later round, so they are left out.
        charged = state["planner_tokens"] - state["discounted_tokens"]
        return charged >= self._limits.max_planner_tokens

    def _end(self, state: SearchState) -> Literal["calc_round", "__end__"]:
        """The calculators' own round, when a limit ends the loop before any of them ran."""
        capped = state["calls_used"] >= self._limits.max_tool_calls or self._out_of_tokens(state)
        owed = state["reserve_calc"] and self._has_calc and state["calc_used"] == 0
        return "calc_round" if owed and capped else "__end__"


def build_search_graph(
    llm: ToolLLMClient,
    tools: Mapping[str, Tool],
    limits: SearchLimits,
    references: References = NO_REFERENCES,
) -> SearchGraph:
    nodes = _Nodes(llm, tools, limits, references)
    graph: StateGraph[SearchState, None, SearchState, SearchState] = StateGraph(SearchState)
    graph.add_node("plan", nodes.plan)
    graph.add_node("act", nodes.act)
    graph.add_edge(START, "plan")
    graph.add_node("calc_round", nodes.calc_round)
    graph.add_conditional_edges("plan", nodes.after_plan, ["act", "calc_round", END])
    graph.add_conditional_edges("act", nodes.after_act, ["plan", "calc_round", END])
    graph.add_edge("calc_round", END)
    return graph.compile()
