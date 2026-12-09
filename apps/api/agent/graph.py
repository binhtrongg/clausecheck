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

from agent.planner_prompt import BAD_CALL, NO_CALLS_LEFT, tool_result_text
from agent.progress import PlanFinished, PlanStarted, ToolFinished, ToolStarted
from agent.tools import Tool, ToolContext
from ports.llm_client import ChatMessage, ToolCall, ToolLLMClient

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SearchLimits:
    max_tool_calls: int = 3
    # Planner input and output tokens together; no new planning round once reached.
    max_planner_tokens: int = 30_000
    max_seconds: float = 60.0
    # Characters of each article the planner reads. The answer step gets the full chunks.
    preview_chars: int = 1500


class SearchState(TypedDict):
    messages: list[ChatMessage]
    pending: tuple[ToolCall, ...]
    calls_used: int
    planner_tokens: int


SearchGraph = CompiledStateGraph[SearchState, None, SearchState, SearchState]


class _Nodes:
    def __init__(self, llm: ToolLLMClient, tools: Mapping[str, Tool], limits: SearchLimits) -> None:
        self._llm = llm
        self._tools = tools
        self._limits = limits

    async def plan(self, state: SearchState) -> SearchState:
        write = get_stream_writer()
        write(PlanStarted())
        specs = [tool.spec for tool in self._tools.values()]
        response = await self._llm.choose_tools(state["messages"], specs)
        write(PlanFinished(len(response.tool_calls), response.input_tokens, response.output_tokens))
        # The planner's own text is never shown or kept for the answer.
        asked = ChatMessage(role="assistant", content="", tool_calls=response.tool_calls)
        return SearchState(
            messages=[*state["messages"], asked],
            pending=response.tool_calls,
            calls_used=state["calls_used"],
            planner_tokens=state["planner_tokens"] + response.input_tokens + response.output_tokens,
        )

    async def act(self, state: SearchState) -> SearchState:
        messages = list(state["messages"])
        used = state["calls_used"]
        for call in state["pending"]:
            if used >= self._limits.max_tool_calls:
                logger.info("tool call dropped: limit of %d reached", used)
                content = NO_CALLS_LEFT
            else:
                used += 1
                content = await self._call(call)
            messages.append(ChatMessage(role="tool", content=content, tool_call_id=call.id))
        return SearchState(
            messages=messages,
            pending=(),
            calls_used=used,
            planner_tokens=state["planner_tokens"],
        )

    async def _call(self, call: ToolCall) -> str:
        tool = self._tools.get(call.name)
        request = tool.parse(call.arguments) if tool else None
        if tool is None or request is None:
            logger.warning("invalid tool call to %r", call.name[:40])
            return BAD_CALL
        write = get_stream_writer()
        write(ToolStarted(request))
        result = await tool.run(request, ToolContext())
        write(ToolFinished(request, result.articles, result.calculation))
        if result.calculation is not None:
            return result.calculation
        return tool_result_text(result.articles, self._limits.preview_chars)

    def after_plan(self, state: SearchState) -> Literal["act", "__end__"]:
        return "act" if state["pending"] else "__end__"

    def after_act(self, state: SearchState) -> Literal["plan", "__end__"]:
        spent = (
            state["calls_used"] >= self._limits.max_tool_calls
            or state["planner_tokens"] >= self._limits.max_planner_tokens
        )
        return "__end__" if spent else "plan"


def build_search_graph(
    llm: ToolLLMClient, tools: Mapping[str, Tool], limits: SearchLimits
) -> SearchGraph:
    nodes = _Nodes(llm, tools, limits)
    graph: StateGraph[SearchState, None, SearchState, SearchState] = StateGraph(SearchState)
    graph.add_node("plan", nodes.plan)
    graph.add_node("act", nodes.act)
    graph.add_edge(START, "plan")
    graph.add_conditional_edges("plan", nodes.after_plan, ["act", END])
    graph.add_conditional_edges("act", nodes.after_act, ["plan", END])
    return graph.compile()
