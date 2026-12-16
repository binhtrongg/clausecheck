"""The frozen test run: the delivery configuration, once, on a frozen test split.

Nothing here may be tuned from its result. Before it calls anything it checks that the
configuration is exactly the frozen one, that the working tree is clean (the git SHA goes into
the report) and that no test run was made before. From apps/api (PYTHONPATH=.:../..):
    uv run python -m eval.runners.shipping_test_run                          # estimate heldout_v2
    uv run python -m eval.runners.shipping_test_run --run --confirm-once     # the one run
Grade it with `eval.runners.shipping_score REPORT.json --split heldout_v2`; that step may be
repeated if the judge fails midway, and never generates again.
"""

import argparse
import asyncio
import logging
import subprocess
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from agent.prompts import PROMPT_VERSION
from app.config import Settings
from eval.runners.dataset import load_frozen_test
from eval.runners.shipping_estimate import describe, estimate
from eval.runners.shipping_run import (
    GOLDEN_DIR,
    REPORTS_DIR,
    ShippingProfile,
    run,
    shipping_settings,
)

logger = logging.getLogger("eval.shipping_test_run")

FROZEN_PROMPT_VERSION = "answer-v3"
TAG = "frozen"
# What `profile=shipping` means after the freeze: flag by flag, what the run must have.
FROZEN_FLAGS: dict[str, bool | str] = {
    "profile": "shipping",
    "agentic": True,
    "calc_tools": True,
    "pending_amendments": True,
    "input_guard": True,
    "pii_masking": True,
    "streaming": True,
    "planner": False,
    "planner_supplement": False,
    "reranker_provider": "none",
    "retrieval_mode": "dense",
    "hybrid_search": False,
    "rerank": False,
    "explicit_article_lookup": False,
    "rewrite_mode": "off",
    "tool_step_reasoning": "default",
    "persona_dam": False,
    "offtopic_skip": False,
    "followup_context": False,
    "user_article_hint": False,
}
FROZEN_V2_FLAGS: dict[str, bool | str | int] = {
    **FROZEN_FLAGS,
    "profile": "shipping_v2",
    "persona_dam": True,
    "offtopic_skip": True,
    "followup_context": True,
    "xref_agentic": True,
    "calc_assumptions": True,
    "limit_notice": True,
    "flag_unverified": True,
    "max_search_calls": 4,
    "reserve_calc_round": True,
    "user_article_hint": True,
}
# Settings the shipping profile gained after the freeze that change nothing the model is asked
# when it answers. The profile may differ from the frozen one in these; a measurement must
# still have the value listed here (no conversation-naming call is made or billed).
BEHAVIOUR_NEUTRAL_FLAGS: dict[str, bool] = {"auto_title": False}


@dataclass(frozen=True)
class FrozenTarget:
    """One frozen benchmark split and the exact delivery config locked to it."""

    name: str
    golden_dir: Path
    split: str
    tag: str
    prompt_version: str
    profile: ShippingProfile
    flags: Mapping[str, bool | str | int]


V1_TARGET = FrozenTarget(
    name="v1",
    golden_dir=GOLDEN_DIR,
    split="test",
    tag=TAG,
    prompt_version=FROZEN_PROMPT_VERSION,
    profile="shipping",
    flags=FROZEN_FLAGS,
)
HELDOUT_V2_TARGET = FrozenTarget(
    name="heldout_v2",
    golden_dir=GOLDEN_DIR / "heldout_v2",
    split="heldout_v2",
    tag="v2-frozen",
    prompt_version="answer-v4",
    profile="shipping_v2",
    flags=FROZEN_V2_FLAGS,
)
TARGETS: dict[str, FrozenTarget] = {
    "v1": V1_TARGET,
    "heldout_v2": HELDOUT_V2_TARGET,
}


def deviations(settings: Settings, target: FrozenTarget = V1_TARGET) -> list[str]:
    """Every setting that is not the frozen value, and a prompt that is not the frozen one."""
    found = [
        f"{name}: {getattr(settings, name)!r}, frozen {value!r}"
        for name, value in {**target.flags, **BEHAVIOUR_NEUTRAL_FLAGS}.items()
        if getattr(settings, name) != value
    ]
    if target.prompt_version != PROMPT_VERSION:
        found.append(f"prompt_version: {PROMPT_VERSION!r}, frozen {target.prompt_version!r}")
    return found


def tree_is_clean() -> bool:
    status = subprocess.run(
        ["git", "status", "--porcelain", "--untracked-files=no"],
        capture_output=True,
        text=True,
        check=True,
    )
    return not status.stdout.strip()


def earlier_runs(target: FrozenTarget = V1_TARGET) -> list[str]:
    return sorted(path.name for path in REPORTS_DIR.glob(f"{target.split}-shipping-{target.tag}-*"))


def refusals(settings: Settings, target: FrozenTarget = V1_TARGET) -> list[str]:
    reasons = deviations(settings, target)
    if not tree_is_clean():
        reasons.append("the working tree has uncommitted changes: the SHA would not say what ran")
    if earlier := earlier_runs(target):
        reasons.append(f"a test run exists already: {earlier[0]}")
    return reasons


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", choices=tuple(TARGETS), default="heldout_v2")
    parser.add_argument("--run", action="store_true", help="really call the providers")
    parser.add_argument("--confirm-once", action="store_true", help="this is the one test run")
    args = parser.parse_args()
    target = TARGETS[args.target]
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    settings = shipping_settings(profile=target.profile)
    questions = load_frozen_test(target.golden_dir, split=target.split)
    found = estimate(
        len(questions), REPORTS_DIR, settings.usage_ledger_file, settings.max_session_usd
    )
    logger.info("%s", describe(found))
    reasons = refusals(settings, target)
    for reason in reasons:
        logger.error("REFUSED: %s", reason)
    if not (args.run and args.confirm_once):
        logger.info("Not run. It needs --run and --confirm-once, and no reason to refuse above.")
        return
    if reasons or not found.within_cap:
        raise SystemExit("nothing was called")
    report = asyncio.run(
        run(
            settings,
            questions,
            found.cap_usd,
            target.tag,
            target.split,
            golden_dir=target.golden_dir,
        )
    )
    path = (
        REPORTS_DIR
        / f"{target.split}-shipping-{target.tag}-{report.started_at:%Y%m%dT%H%M%SZ}.json"
    )
    path.write_text(report.model_dump_json(indent=2) + "\n", encoding="utf-8")
    logger.info(
        "saved %s, %.4f USD, SHA %s", path.name, report.usage.cost_usd, report.config.git_commit
    )


if __name__ == "__main__":
    main()
