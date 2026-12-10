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

from agent.calc.tools import CalcTool
from agent.calc_round import calc_round_messages
from agent.no_search import NO_SEARCH_SPEC, split_no_search
from agent.planner_budget import PlannerBudget, ToolRead
from agent.planner_prompt import BAD_CALL, NO_CALLS_LEFT, tool_result_text
from agent.progress import (
    CalcRoundFinished,
    Expanded,
    PlanFinished,
    PlanStarted,
    ToolFinished,
    ToolStarted,
)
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
    # Planner input and output tokens together; no new planning round once reached.
    max_planner_tokens: int = 30_000
    max_seconds: float = 60.0
    # Characters of each article the planner reads. The answer step gets the full chunks.
    preview_chars: int = 1500
    # To estimate what a planning call will send; used only when references are fetched.
    chars_per_token: float = 2.3


class SearchState(TypedDict):
    messages: list[ChatMessage]
    pending: tuple[ToolCall, ...]
    calls_used: int
    calc_used: int
    # False when a round did nothing (every call was refused), so that the loop can end.
    progressed: bool
    planner_tokens: int
    # Whether the first round may end the turn without a search.
    offer_no_search: bool
    # Articles that searches and reads returned, and those fetched as their references.
    searched: tuple[int, ...]
    expanded: tuple[int, ...]
    # The results the planner may be given less of, and what fetched articles have cost it.
    reads: tuple[ToolRead, ...]
    discounted_tokens: int
    # Whether a round is kept for the calculators should the searches or the tokens run out,
    # and what has been found, which that round is told about.
    reserve_calc: bool
    found: tuple[RetrievedArticle, ...]


SearchGraph = CompiledStateGraph[SearchState, None, SearchState, SearchState]


class _Nodes:
    def __init__(
        self,
        llm: ToolLLMClient,
        tools: Mapping[str, Tool],
        limits: SearchLimits,
        xref: CrossReferences | None,
    ) -> None:
        self._llm = llm
        self._xref = xref
        self._tools = tools
        self._limits = limits
        self._has_calc = any(isinstance(tool, CalcTool) for tool in tools.values())
        self._budget = (
            PlannerBudget(limits.max_planner_tokens, limits.chars_per_token) if xref else None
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
                out_of_searches=state["calls_used"] >= self._limits.max_tool_calls
                and any(not self._is_calc(call) for call in calls),
                discounted_tokens=discount,
            )
        )
        # The planner's own text is never shown or kept for the answer.
        asked = ChatMessage(role="assistant", content="", tool_calls=calls)
        return SearchState(
            messages=[*messages, asked],
            pending=calls,
            calls_used=state["calls_used"],
            calc_used=state["calc_used"],
            progressed=True,
            planner_tokens=state["planner_tokens"] + response.input_tokens + response.output_tokens,
            offer_no_search=state["offer_no_search"],
            searched=state["searched"],
            expanded=state["expanded"],
            reads=reads,
            discounted_tokens=state["discounted_tokens"] + discount,
            reserve_calc=state["reserve_calc"],
            found=state["found"],
        )

    def _fitted(
        self, state: SearchState, specs: list[ToolSpec]
    ) -> tuple[list[ChatMessage], tuple[ToolRead, ...]]:
        if self._budget is None or self._xref is None:
            return state["messages"], state["reads"]
        return self._budget.fit(
            state["messages"],
            specs,
            state["reads"],
            state["planner_tokens"],
            self._xref.citations(state["searched"]),
        )

    def _is_calc(self, call: ToolCall) -> bool:
        return isinstance(self._tools.get(call.name), CalcTool)

    async def act(self, state: SearchState) -> SearchState:
        messages = list(state["messages"])
        searches, calcs = state["calls_used"], state["calc_used"]
        progressed = False
        searched, expanded = state["searched"], state["expanded"]
        reads, seen = state["reads"], state["found"]
        for call in state["pending"]:
            calc = self._is_calc(call)
            used, limit = (
                (calcs, self._limits.max_calc_calls)
                if calc
                else (
                    searches,
                    self._limits.max_tool_calls,
                )
            )
            if used >= limit:
                logger.info("tool call dropped: limit of %d reached", limit)
                content = NO_CALLS_LEFT
            else:
                progressed = True
                searches, calcs = (searches, calcs + 1) if calc else (searches + 1, calcs)
                content, found = await self._call(call)
                if not calc and found:
                    searched = (*searched, *(a.article_no for a in found))
                    extra = self._expand(searched, expanded)
                    seen = (*seen, *found, *extra)
                    expanded = (*expanded, *(a.article_no for a in extra))
                    if self._budget:
                        read = ToolRead(call.id, found, extra, self._limits.preview_chars)
                        reads = (*reads, read)
                        content = read.text()
            messages.append(ChatMessage(role="tool", content=content, tool_call_id=call.id))
        return SearchState(
            messages=messages,
            pending=(),
            calls_used=searches,
            calc_used=calcs,
            progressed=progressed,
            planner_tokens=state["planner_tokens"],
            offer_no_search=state["offer_no_search"],
            searched=searched,
            expanded=expanded,
            reads=reads,
            discounted_tokens=state["discounted_tokens"],
            reserve_calc=state["reserve_calc"],
            found=seen,
        )

    def _expand(
        self, searched: tuple[int, ...], expanded: tuple[int, ...]
    ) -> tuple[RetrievedArticle, ...]:
        if self._xref is None:
            return ()
        extra = self._xref.expand(searched, {*searched, *expanded})
        if extra:
            get_stream_writer()(Expanded(extra))
        return extra

    async def _call(self, call: ToolCall) -> tuple[str, tuple[RetrievedArticle, ...]]:
        """The text the planner reads, and the articles the call returned."""
        tool = self._tools.get(call.name)
        request = tool.parse(call.arguments) if tool else None
        if tool is None or request is None:
            logger.warning("invalid tool call to %r", call.name[:40])
            return BAD_CALL, ()
        write = get_stream_writer()
        write(ToolStarted(request))
        result = await tool.run(request, ToolContext())
        write(ToolFinished(request, result.articles, result.calculation))
        if result.calculation is not None:
            return result.calculation, result.articles
        return tool_result_text(result.articles, self._limits.preview_chars), result.articles

    async def calc_round(self, state: SearchState) -> SearchState:
        """One call that offers only the calculators, outside the search and token budgets.

        Its cost still counts: the client meters every call. It leads nowhere but the end.
        """
        specs = [tool.spec for tool in self._tools.values() if isinstance(tool, CalcTool)]
        question = state["messages"][1].content
        messages = calc_round_messages(
            question, state["found"], specs, self._limits.chars_per_token
        )
        response = await self._llm.choose_tools(messages, specs)
        calls = tuple(c for c in response.tool_calls if self._is_calc(c))
        calls = calls[: self._limits.max_calc_calls]
        write = get_stream_writer()
        write(CalcRoundFinished(len(calls), response.input_tokens, response.output_tokens))
        for call in calls:
            await self._call(call)
        return state

    def after_plan(self, state: SearchState) -> Literal["act", "calc_round", "__end__"]:
        return "act" if state["pending"] else self._end(state)

    def after_act(self, state: SearchState) -> Literal["plan", "calc_round", "__end__"]:
        searches_spent = state["calls_used"] >= self._limits.max_tool_calls
        calcs_spent = state["calc_used"] >= self._limits.max_calc_calls or not self._has_calc
        finished = (
            (searches_spent and calcs_spent)
            or not state["progressed"]
            or self._out_of_tokens(state)
        )
        return self._end(state) if finished else "plan"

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
    xref: CrossReferences | None = None,
) -> SearchGraph:
    nodes = _Nodes(llm, tools, limits, xref)
    graph: StateGraph[SearchState, None, SearchState, SearchState] = StateGraph(SearchState)
    graph.add_node("plan", nodes.plan)
    graph.add_node("act", nodes.act)
    graph.add_edge(START, "plan")
    graph.add_node("calc_round", nodes.calc_round)
    graph.add_conditional_edges("plan", nodes.after_plan, ["act", "calc_round", END])
    graph.add_conditional_edges("act", nodes.after_act, ["plan", "calc_round", END])
    graph.add_edge("calc_round", END)
    return graph.compile()
