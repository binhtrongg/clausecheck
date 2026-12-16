"""One model per step of a run, where the settings give a step its own reasoning or cap.

Each is the same adapter with other settings. A step left at "default" shares the base
instance, so with every flag off there is only one.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from adapters.providers.usage import UsageMeter
from app.agent_tuning_config import StepReasoning
from app.config import Settings
from app.providers import build_llm
from ports.clock import Clock
from ports.llm_client import ToolLLMClient

Step = Literal["planner_round1", "planner_later", "calc_fallback", "answer"]


@dataclass(frozen=True)
class StepModels:
    planner_round1: ToolLLMClient
    planner_later: ToolLLMClient
    calc_fallback: ToolLLMClient
    answer: ToolLLMClient

    @classmethod
    def shared(cls, llm: ToolLLMClient) -> "StepModels":
        return cls(llm, llm, llm, llm)

    def wrapped(self, wrap: Callable[[Step, ToolLLMClient], ToolLLMClient]) -> "StepModels":
        """For measurements: each step's model inside a wrapper that knows the step."""
        return StepModels(
            wrap("planner_round1", self.planner_round1),
            wrap("planner_later", self.planner_later),
            wrap("calc_fallback", self.calc_fallback),
            wrap("answer", self.answer),
        )


def _tool_step(
    settings: Settings,
    base: ToolLLMClient,
    build: Callable[[Settings], ToolLLMClient],
    reasoning: StepReasoning,
    max_tokens: int | None = None,
) -> ToolLLMClient:
    if reasoning == "default" and max_tokens is None:
        return base
    update: dict[str, object] = {}
    if reasoning != "default":
        update["tool_step_reasoning"] = reasoning
    if max_tokens is not None:
        update["generator_max_output_tokens"] = max_tokens
    return build(settings.model_copy(update=update))


def build_step_models(
    settings: Settings, base: ToolLLMClient, meter: UsageMeter, clock: Clock
) -> StepModels:
    def build(changed: Settings) -> ToolLLMClient:
        return build_llm(changed, meter, clock)

    return StepModels(
        planner_round1=_tool_step(settings, base, build, settings.reasoning_planner_round1),
        planner_later=_tool_step(settings, base, build, settings.reasoning_planner_later_rounds),
        calc_fallback=_tool_step(
            settings,
            base,
            build,
            settings.reasoning_calc_fallback,
            settings.calc_fallback_max_output_tokens,
        ),
        # The base client already carries `reasoning_answer`, which only tool-less calls use.
        answer=base,
    )
