"""Judge the oracle and dense-only answers with the same judge and compare them.

From apps/api: PYTHONPATH=.:../.. uv run python -m eval.runners.oracle_score DENSE1 DENSE2 O1 O2
(file names inside eval/reports). Judging resumes where it stopped.
"""

import argparse
import asyncio
import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from agent.prompts import is_refusal
from app.config import Settings
from app.providers import build_judge_llm
from eval.judge.cases import CaseSource
from eval.judge.grades import soft_score
from eval.judge.identity import (
    JudgeIdentity,
    JudgeRefused,
    file_suffix,
    judge_identity,
)
from eval.judge.llm_judge import LLMJudge
from eval.judge.runs import JudgeRecord, read_records, run_passes
from eval.runners.dev_run import EVAL_DIR
from eval.runners.judge_common import add_allow_new_judge, checked_dir
from eval.runners.report import Report
from ports.errors import BudgetExceededError

logger = logging.getLogger("eval.oracle_score")

REPORTS = EVAL_DIR / "reports"
JUDGE_DIR = REPORTS / "oracle-judge"
LEDGER = EVAL_DIR.parent / "data/cache/judge_oracle_usage.json"
MAX_USD = 0.5
CONDITIONS = ("dense", "dense", "oracle", "oracle")


@dataclass(frozen=True)
class Scored:
    soft: float
    behavior_ok: bool
    refused: bool
    violations: int
    citations_ok: bool


@dataclass(frozen=True)
class Run:
    condition: str
    scores: dict[str, Scored]


def verdict_on(before: float, after: float) -> str:
    if abs(after - before) < 1e-9:
        return "same"
    return "better" if after > before else "worse"


def mean(values: Sequence[float]) -> float | None:
    return sum(values) / len(values) if values else None


def per_question(runs: Sequence[Run], condition: str) -> dict[str, float]:
    """Soft score of each question, averaged over the runs of one condition."""
    chosen = [r.scores for r in runs if r.condition == condition]
    shared = set.intersection(*(set(s) for s in chosen))
    return {i: sum(s[i].soft for s in chosen) / len(chosen) for i in sorted(shared)}


@dataclass(frozen=True)
class Grader:
    judge: LLMJudge
    identity: JudgeIdentity
    directory: Path


async def judge_report(grader: Grader, name: str, ids: Sequence[str]) -> list[JudgeRecord]:
    source = CaseSource(REPORTS / name)
    cases = {i: source.case(i) for i in ids}
    out = grader.directory / name.replace(".json", ".jsonl")
    failures = await run_passes(
        grader.judge, cases, out, provider=grader.identity.provider, run_report=name, passes=1
    )
    for failure in failures:
        logger.error("%s: %s", name, failure)
    return read_records(out)


def score(
    name: str,
    records: Sequence[JudgeRecord],
    split: str = "dev",
    golden_dir: Path | None = None,
) -> dict[str, Scored]:
    source = CaseSource(REPORTS / name, golden_dir=golden_dir, split=split)
    scores: dict[str, Scored] = {}
    for record in records:
        case = source.case(record.question_id)
        judged = record.judgement
        soft = soft_score(
            [(case.key_points[p.index - 1].required, p.verdict) for p in judged.key_points]
        )
        if soft is None:
            logger.warning("%s has no required point: left out", record.question_id)
            continue
        scores[record.question_id] = Scored(
            soft=soft,
            behavior_ok=judged.behavior_ok,
            refused=is_refusal(case.answer),
            violations=len(judged.violations),
            citations_ok=judged.citations_ok,
        )
    return scores


def summary(runs: Sequence[Run], groups: Mapping[str, str], ids: Sequence[str]) -> list[str]:
    """One line per condition and run over the given questions."""
    lines = []
    for number, run in enumerate(runs):
        rows = [run.scores[i] for i in ids if i in run.scores]
        soft = mean([r.soft for r in rows])
        if soft is None:
            lines.append(f"{run.condition} run {number % 2 + 1}: no judged answer")
            continue
        by_group = {
            g: mean([run.scores[i].soft for i in ids if groups[i] == g and i in run.scores])
            for g in sorted({groups[i] for i in ids})
        }
        lines.append(
            f"{run.condition} run {number % 2 + 1}: n={len(rows)} soft={soft:.3f} "
            + " ".join(f"{g}={v:.3f}" for g, v in by_group.items() if v is not None)
            + f" behavior_ok={sum(r.behavior_ok for r in rows)}"
            + f" refused={sum(r.refused for r in rows)}"
            + f" violations={sum(r.violations for r in rows)}"
            + f" citations_ok={sum(r.citations_ok for r in rows)}"
        )
    return lines


def _open(names: Sequence[str], allow_new_judge: bool) -> tuple[Grader, list[str]]:
    identity = judge_identity(Settings())
    reports = [
        Report.model_validate_json((REPORTS / name).read_text(encoding="utf-8")) for name in names
    ]
    try:
        directory, warnings = checked_dir(JUDGE_DIR, identity, reports, allow=allow_new_judge)
    except JudgeRefused as exc:
        raise SystemExit(str(exc)) from None
    ledger = LEDGER.with_stem(LEDGER.stem + file_suffix(identity))
    llm, _ = build_judge_llm(Settings(max_judge_usd=MAX_USD, judge_ledger_file=ledger))
    return Grader(LLMJudge(llm), identity, directory), warnings


async def run(names: Sequence[str], *, allow_new_judge: bool = False) -> None:
    base = CaseSource(REPORTS / names[2])
    ids = list(base.results)
    groups = {i: r.group for i, r in base.results.items()}
    apart = {i for i in ids if base.questions[i].attachments or groups[i] == "D"}
    main_ids = [i for i in ids if i not in apart]

    grader, warnings = _open(names, allow_new_judge)
    print(f"Judge: {grader.identity.id}", *warnings[:1], sep="\n")
    grader.directory.mkdir(exist_ok=True)
    runs: list[Run] = []
    records: list[JudgeRecord] = []
    try:
        for condition, name in zip(CONDITIONS, names, strict=True):
            found = await judge_report(grader, name, ids)
            records += found
            runs.append(Run(condition, score(name, found)))
    except BudgetExceededError as exc:
        raise SystemExit(f"stopped at the cap: {exc}") from None

    print("MAIN", *summary(runs, groups, main_ids), sep="\n")
    for i in sorted(apart):
        print("APART", i, groups[i], *summary(runs, groups, [i]), sep="\n  ")
    dense, oracle = per_question(runs, "dense"), per_question(runs, "oracle")
    for i in ids:
        if i in dense and i in oracle:
            soft = [f"{r.scores[i].soft:.2f}" for r in runs if i in r.scores]
            change = verdict_on(dense[i], oracle[i])
            print(f"Q {i} {groups[i]}{' apart' if i in apart else ''} {soft} {change}")
    points = [p for r in records for p in r.judgement.key_points]
    print(
        f"judged {len(records)}, evidence_invalid {sum(p.evidence_invalid for p in points)} "
        f"of {len(points)}, tokens in {sum(r.input_tokens for r in records)} "
        f"out {sum(r.output_tokens for r in records)}, "
        f"cost {sum(r.cost_usd for r in records):.4f} USD"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", nargs=4, help="dense run 1, dense run 2, oracle 1, oracle 2")
    add_allow_new_judge(parser)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    names = [Path(name).name for name in args.reports]
    asyncio.run(run(names, allow_new_judge=args.allow_new_judge))


if __name__ == "__main__":
    main()
