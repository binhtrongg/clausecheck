"""Flags that trade tokens and time in the agent, each measured before use (part of Settings).

All are off by default: the default behaviour does not change.
"""

from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings

# "default" leaves the step as it is: `tool_step_reasoning` for the steps that choose tools,
# the provider's own default (on) for the answer.
StepReasoning = Literal["default", "none", "low"]
# "plan_once": one planning round, a second only by the rules in agent/plan_once.py.
PlannerArchitecture = Literal["default", "plan_once"]


class AgentTuningSettings(BaseSettings):
    # Leave out of a tool result what an earlier one already sent. Needs `agentic`.
    dedupe_resent_articles: bool = False
    # Start the searches of one planning round together.
    parallel_tools: bool = False
    # Offer the calculators only when the question looks like a calculation.
    calc_schema_on_demand: bool = False
    # Keep `no_search_needed` in the tool list after the first round (prompt cache).
    stable_tool_list: bool = False
    # At most 3, or 2, planning rounds that run tools; 2 wins when both are on.
    planner_round_cap_3: bool = False
    planner_round_cap_2: bool = False
    planner_architecture: PlannerArchitecture = "default"
    reasoning_planner_round1: StepReasoning = "default"
    reasoning_planner_later_rounds: StepReasoning = "default"
    reasoning_answer: StepReasoning = "default"
    reasoning_calc_fallback: StepReasoning = "default"
    # Output cap of the calculator round; a reply cut there ends the round without a
    # calculation. None keeps `generator_max_output_tokens`, where a cut is an error.
    calc_fallback_max_output_tokens: int | None = Field(default=None, gt=0)

    @property
    def max_planner_rounds(self) -> int | None:
        # plan_once has its own rule for a second round, and never goes past two.
        if self.planner_round_cap_2 or self.planner_architecture == "plan_once":
            return 2
        return 3 if self.planner_round_cap_3 else None
