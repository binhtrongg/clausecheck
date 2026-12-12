"""The frozen test run: the delivery configuration, once, on the 24 frozen test questions.

Nothing here may be tuned from its result. Before it calls anything it checks that the
configuration is exactly the frozen one, that the working tree is clean (the git SHA goes into
the report) and that no test run was made before. From apps/api (PYTHONPATH=.:../..):
    uv run python -m eval.runners.shipping_test_run                          # estimate only
    uv run python -m eval.runners.shipping_test_run --run --confirm-once     # the one run
Grade it with `eval.runners.shipping_score REPORT.json --split test`; that step may be repeated
if the judge fails midway, and never generates again.
"""

import argparse
import asyncio
import logging
import subprocess

from agent.prompts import PROMPT_VERSION
from app.config import Settings
from eval.runners.dataset import load_frozen_test
from eval.runners.shipping_estimate import describe, estimate
from eval.runners.shipping_run import GOLDEN_DIR, REPORTS_DIR, run, shipping_settings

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
# Settings the shipping profile gained after the freeze that change nothing the model is asked
# when it answers. The profile may differ from the frozen one in these; a measurement must
# still have the value listed here (no conversation-naming call is made or billed).
BEHAVIOUR_NEUTRAL_FLAGS: dict[str, bool] = {"auto_title": False}


def deviations(settings: Settings) -> list[str]:
    """Every setting that is not the frozen value, and a prompt that is not the frozen one."""
    found = [
        f"{name}: {getattr(settings, name)!r}, frozen {value!r}"
        for name, value in {**FROZEN_FLAGS, **BEHAVIOUR_NEUTRAL_FLAGS}.items()
        if getattr(settings, name) != value
    ]
    if PROMPT_VERSION != FROZEN_PROMPT_VERSION:
        found.append(f"prompt_version: {PROMPT_VERSION!r}, frozen {FROZEN_PROMPT_VERSION!r}")
    return found


def tree_is_clean() -> bool:
    status = subprocess.run(
        ["git", "status", "--porcelain", "--untracked-files=no"],
        capture_output=True,
        text=True,
        check=True,
    )
    return not status.stdout.strip()


def earlier_runs() -> list[str]:
    return sorted(path.name for path in REPORTS_DIR.glob(f"test-shipping-{TAG}-*"))


def refusals(settings: Settings) -> list[str]:
    reasons = deviations(settings)
    if not tree_is_clean():
        reasons.append("the working tree has uncommitted changes: the SHA would not say what ran")
    if earlier := earlier_runs():
        reasons.append(f"a test run exists already: {earlier[0]}")
    return reasons


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", help="really call the providers")
    parser.add_argument("--confirm-once", action="store_true", help="this is the one test run")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    settings = shipping_settings()
    questions = load_frozen_test(GOLDEN_DIR)
    found = estimate(
        len(questions), REPORTS_DIR, settings.usage_ledger_file, settings.max_session_usd
    )
    logger.info("%s", describe(found))
    reasons = refusals(settings)
    for reason in reasons:
        logger.error("REFUSED: %s", reason)
    if not (args.run and args.confirm_once):
        logger.info("Not run. It needs --run and --confirm-once, and no reason to refuse above.")
        return
    if reasons or not found.within_cap:
        raise SystemExit("nothing was called")
    report = asyncio.run(run(settings, questions, found.cap_usd, TAG, "test"))
    path = REPORTS_DIR / f"test-shipping-{TAG}-{report.started_at:%Y%m%dT%H%M%SZ}.json"
    path.write_text(report.model_dump_json(indent=2) + "\n", encoding="utf-8")
    logger.info(
        "saved %s, %.4f USD, SHA %s", path.name, report.usage.cost_usd, report.config.git_commit
    )


if __name__ == "__main__":
    main()
