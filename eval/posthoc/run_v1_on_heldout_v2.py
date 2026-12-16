"""Post-hoc run of the v1 configuration on the held-out v2 questions.

`shipping` on main is no longer v1: the answer prompt version is one constant shared by every
profile and the planner prompt changed too. So this runs inside a checkout of the tag
`eval-frozen-244750e`, from its `apps/api`, with the old code untouched:

    git worktree add --detach ../v1 eval-frozen-244750e
    cd ../v1/apps/api
    PYTHONPATH=.:../..:../../scripts uv run python \\
        <main>/eval/posthoc/run_v1_on_heldout_v2.py --main-root <main>

Without `--run` nothing leaves the machine. The old runner only reads split `test` of its own
golden folder, so its paths, session cap and env file are overridden here at run time.
"""

import argparse
import asyncio
import logging
import os
import socket
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from eval.runners import dataset, shipping_run, shipping_test_run
from eval.runners.report import Report

from adapters.fakes.llm import ScriptedLLM
from adapters.providers.usage import Caps
from app import composition, providers
from app.config import Settings

SPLIT = "heldout_v2"
TAG = "v1-posthoc"
QUESTIONS = 46
CAP_USD = 0.25
EXPECTED_COMMIT = "244750e"

logger = logging.getLogger("eval.v1_posthoc")


@dataclass(frozen=True)
class Paths:
    golden: Path
    out: Path
    cache: Path
    ledger: Path
    env_file: Path


def paths_under(main_root: Path) -> Paths:
    root = main_root.resolve()
    return Paths(
        golden=root / "eval/golden/heldout_v2",
        out=root / "eval/reports",
        cache=root / "data/cache/embeddings",
        ledger=root / "data/cache/v1_posthoc_usage.json",
        env_file=root / ".env",
    )


class _DeepSeekCalls(logging.Handler):
    """Counts requests to the generator, dropped attempts included. No URL is printed."""

    def __init__(self) -> None:
        super().__init__(logging.INFO)
        self.count = 0

    def emit(self, record: logging.LogRecord) -> None:
        self.count += "api.deepseek.com" in record.getMessage()


def check_tree() -> None:
    def git(*args: str) -> str:
        return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout

    head = git("rev-parse", "--short", "HEAD").strip()
    if head != EXPECTED_COMMIT or git("status", "--porcelain").strip():
        raise SystemExit(f"need a clean checkout of {EXPECTED_COMMIT}, got {head}")


def point_runner_at(paths: Paths) -> list[dataset.DevQuestion]:
    shipping_run.GOLDEN_DIR = paths.golden
    shipping_run.REPORTS_DIR = paths.out
    shipping_run.SESSION_CAP_USD = CAP_USD
    questions = dataset._load(paths.golden, SPLIT)
    if len(questions) != QUESTIONS:
        raise SystemExit(f"expected {QUESTIONS} questions, read {len(questions)}")
    if found := sorted(paths.out.glob(f"{SPLIT}-shipping-{TAG}-*")):
        raise SystemExit(f"this run was made already: {found[0].name}")
    return questions


def frozen_settings(paths: Paths, *, fake: bool) -> Settings:
    if fake:
        settings = Settings(
            profile="shipping",
            vector_store="memory",
            embedder_provider="fake",
            generator_provider="fake",
            max_session_usd=CAP_USD,
            embedding_cache_dir=None,
            usage_ledger_file=None,
        )
    else:
        base = shipping_run.shipping_settings()
        settings = base.model_copy(
            update={"embedding_cache_dir": paths.cache, "usage_ledger_file": paths.ledger}
        )
    if found := shipping_test_run.deviations(settings):
        raise SystemExit(f"not the frozen v1 configuration: {found}")
    return settings


def save(report: Report, paths: Paths) -> Path:
    name = f"{SPLIT}-shipping-{TAG}-{report.started_at:%Y%m%dT%H%M%SZ}.json"
    path = paths.out / name
    path.write_text(report.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return path


def talkative_fake(replies: object) -> ScriptedLLM:
    """The stock fake has no replies; this one has one for every call of a full pass."""
    return ScriptedLLM(["Trả lời thử [Điều 36, khoản 1]."] * 1000)


def dry_run(paths: Paths, questions: list[dataset.DevQuestion]) -> None:
    """Real settings build a container and nothing is asked; then a full pass on fakes."""

    def refuse(*_: object) -> None:
        raise RuntimeError("the dry run tried to open a connection")

    # Patching the class is the point: no adapter, real or fake, may reach the network here.
    socket.socket.connect = refuse  # type: ignore[method-assign]
    real = frozen_settings(paths, fake=False)
    container = composition.build_container(real, Caps(CAP_USD, CAP_USD, 0))
    logger.info("generator %s, embedder %s", container.llm.model_id, container.embedder.model_id)
    fake = frozen_settings(paths, fake=True)
    vars(providers)["ScriptedLLM"] = talkative_fake
    scratch = Path(tempfile.mkdtemp(prefix="v1-posthoc-dry-"))
    shipping_run.REPORTS_DIR = scratch
    report = asyncio.run(shipping_run.run(fake, questions, CAP_USD, "dry", SPLIT))
    answered = sum(r.answer is not None for r in report.results)
    (scratch / "dry.json").write_text(report.model_dump_json(), encoding="utf-8")
    logger.info(
        "dry run on fakes: %d/%d answered, SHA %s",
        answered,
        len(questions),
        report.config.git_commit,
    )


def real_run(paths: Paths, questions: list[dataset.DevQuestion]) -> None:
    settings = frozen_settings(paths, fake=False)
    built: list[composition.Container] = []

    def keep(chosen: Settings, caps: Caps) -> composition.Container:
        built.append(composition.build_container(chosen, caps))
        return built[-1]

    vars(shipping_run)["build_container"] = keep
    calls = _DeepSeekCalls()
    httpx_log = logging.getLogger("httpx")
    httpx_log.setLevel(logging.INFO)
    httpx_log.addHandler(calls)
    httpx_log.propagate = False
    report = asyncio.run(shipping_run.run(settings, questions, CAP_USD, TAG, SPLIT))
    used = built[-1].meter.run
    path = save(report, paths)
    logger.info("saved %s, SHA %s", path.name, report.config.git_commit)
    logger.info(
        "all attempts: %.6f USD, %d generator requests, %d input and %d output tokens",
        used.cost_usd,
        calls.count,
        used.input_tokens,
        used.output_tokens,
    )
    logger.info("kept answers only: %.6f USD", report.usage.cost_usd)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--main-root", type=Path, required=True, help="checkout of main")
    parser.add_argument("--run", action="store_true", help="really call the providers, once")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    paths = paths_under(args.main_root)
    Settings.model_config["env_file"] = str(paths.env_file)
    # Today's .env may name a file store the old code does not know; a run uses none.
    os.environ["CLAUSECHECK_FILE_STORE"] = "memory"
    check_tree()
    questions = point_runner_at(paths)
    if args.run:
        real_run(paths, questions)
    else:
        dry_run(paths, questions)


if __name__ == "__main__":
    main()
