"""The one call that offers only the calculators, outside the search and token budgets.

Its cost still counts: the client meters every call. It leads nowhere but the end.
"""

import logging
from collections.abc import Mapping
from dataclasses import dataclass

from langgraph.config import get_stream_writer

from agent.act_round import parse_call, run_tool
from agent.calc.tools import CalcTool
from agent.calc_round import calc_round_messages
from agent.progress import CalcRoundFinished
from agent.search_state import SearchLimits, SearchState
from agent.tools import Tool, ToolContext
from ports.errors import OutputTruncatedError
from ports.llm_client import LLMResponse, ToolLLMClient

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class CalcStep:
    llm: ToolLLMClient
    tools: Mapping[str, Tool]
    limits: SearchLimits
    # A reply cut at the output limit then ends the round with no calculation.
    tolerate_truncated: bool = False

    async def _ask(self, state: SearchState) -> LLMResponse | None:
        specs = [tool.spec for tool in self.tools.values() if isinstance(tool, CalcTool)]
        question = state["messages"][1].content
        messages = calc_round_messages(question, state["found"], specs, self.limits.chars_per_token)
        try:
            with state["timings"].planning():
                return await self.llm.choose_tools(messages, specs)
        except OutputTruncatedError:
            if not self.tolerate_truncated:
                raise
            logger.warning("calc round cut at its output limit: no calculation")
            return None

    async def run(self, state: SearchState) -> None:
        response = await self._ask(state)
        asked = response.tool_calls if response else ()
        calls = tuple(c for c in asked if isinstance(self.tools.get(c.name), CalcTool))
        calls = calls[: self.limits.max_calc_calls]
        write = get_stream_writer()
        tokens_in = response.input_tokens if response else 0
        tokens_out = response.output_tokens if response else 0
        write(CalcRoundFinished(len(calls), tokens_in, tokens_out))
        with state["timings"].acting():
            for call in calls:
                if parsed := parse_call(self.tools, call):
                    await run_tool(*parsed, ToolContext(user_texts=state["user_texts"]))
