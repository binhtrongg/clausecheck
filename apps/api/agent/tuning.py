"""Ways to spend fewer tokens or less time, each off by default and measured on its own."""

from dataclasses import dataclass

from ports.llm_client import ToolLLMClient


@dataclass(frozen=True)
class AgentTuning:
    # Leave out of a tool result what an earlier one already sent.
    dedupe_resent_articles: bool = False
    # Start the searches of one round together.
    parallel_tools: bool = False
    # Tell the planner about the calculators only when the question looks like a calculation.
    calc_schema_on_demand: bool = False
    # Keep offering `no_search_needed` after the first round, so that the tool list does not
    # change and the provider's prompt cache holds.
    stable_tool_list: bool = False
    # One planning round, a second only when agent/plan_once.py asks for it.
    plan_once: bool = False
    # Planning rounds that may run tools; None for no limit of its own.
    max_tool_rounds: int | None = None
    # Models for the steps that need other settings than the first planning round.
    later_rounds_llm: ToolLLMClient | None = None
    calc_llm: ToolLLMClient | None = None
    # A calculator round cut at its output limit ends without a calculation, not in an error.
    tolerate_truncated_calc: bool = False


NO_TUNING = AgentTuning()
