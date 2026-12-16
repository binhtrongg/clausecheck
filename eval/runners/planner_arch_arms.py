"""The arms of the plan_once measurement. Every flag an arm depends on is given in both,
so that a .env cannot blur the comparison.

A: the configuration `main` runs (shipping_v2, agentic, one planner round cap as is).
C1, C2: plan_once, the same configuration twice, for the run-to-run noise.
R: `planner_round_cap_2` alone, the control that a plain round cap is enough.
"""

from collections.abc import Mapping
from typing import Literal

from app.config import Settings

Arm = Literal["A", "C1", "C2", "R"]
ARMS: tuple[Arm, ...] = ("A", "C1", "C2", "R")
# The three arms of a question that are run back to back, in turns, so that the one that
# goes first (which pays for the warm provider cache) is not always the same arm.
TRIO: tuple[Arm, ...] = ("A", "C1", "C2")
TRIO_ORDERS: tuple[tuple[Arm, ...], ...] = (
    ("A", "C1", "C2"),
    ("C1", "C2", "A"),
    ("C2", "A", "C1"),
)
ARM_FLAGS: Mapping[Arm, Mapping[str, str | bool]] = {
    "A": {"planner_architecture": "default", "planner_round_cap_2": False},
    "C1": {"planner_architecture": "plan_once", "planner_round_cap_2": False},
    "C2": {"planner_architecture": "plan_once", "planner_round_cap_2": False},
    "R": {"planner_architecture": "default", "planner_round_cap_2": True},
}


def arm_settings(base: Settings, arm: Arm) -> Settings:
    return base.model_copy(update=dict(ARM_FLAGS[arm]))


def trio_order(question_index: int) -> tuple[Arm, ...]:
    return TRIO_ORDERS[question_index % len(TRIO_ORDERS)]
