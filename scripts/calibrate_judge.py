"""Calibrate the LLM judge against the owner's hand grades (dev questions only).

From apps/api:
  PYTHONPATH=.:../.. uv run python ../../scripts/calibrate_judge.py prepare --set set2
  PYTHONPATH=.:../.. uv run python ../../scripts/calibrate_judge.py run-judge --set set2
  PYTHONPATH=.:../.. uv run python ../../scripts/calibrate_judge.py compare --set set2
"""

from __future__ import annotations

import argparse
import asyncio
import logging
from dataclasses import dataclass
from pathlib import Path

from eval.judge.cases import ROOT, CaseSource
from eval.judge.compare import render
from eval.judge.grades import HumanGrade
from eval.judge.llm_judge import LLMJudge
from eval.judge.prepare import refused, render_sheet, render_template, select
from eval.judge.rubric import RUBRIC_VERSION
from eval.judge.runs import JudgeRecord, read_records, run_passes, self_agreement
from pydantic import BaseModel

from app.config import Settings
from app.providers import build_judge_llm
from ports.errors import BudgetExceededError
from ports.judge import JudgeCase

JUDGE_DIR = ROOT / "eval/judge"
# The first dense-only answer run, made on a clean commit.
RUN_REPORT = ROOT / "eval/reports/dev-answers-20261208T200207Z.json"
# Sample "v1" lives in eval/judge itself; later samples have their own directory.
FIRST_SAMPLE = "v1"
# The second sample draws different questions: group C has only one dev question left.
NEW_QUOTAS = {"A": 3, "B": 3, "C": 1, "D": 1, "E": 2}
EVIDENCE_CHECK = JUDGE_DIR / "evidence_check_v2.jsonl"
PASSES = 2


class CalibrationSet(BaseModel):
    run_report: str
    rubric_version: str
    question_ids: list[str]


@dataclass(frozen=True)
class Sample:
    folder: Path

    @property
    def set_file(self) -> Path:
        return self.folder / "calibration_set.json"

    @property
    def sheet(self) -> Path:
        return self.folder / "calibration_sheet.md"

    @property
    def template(self) -> Path:
        return self.folder / "human_grades.template.jsonl"

    @property
    def grades(self) -> Path:
        return self.folder / "human_grades.jsonl"

    @property
    def outputs(self) -> Path:
        return self.folder / "judge_outputs.jsonl"

    @property
    def chosen(self) -> CalibrationSet:
        return CalibrationSet.model_validate_json(self.set_file.read_text(encoding="utf-8"))


def sample_of(name: str) -> Sample:
    return Sample(JUDGE_DIR if name == FIRST_SAMPLE else JUDGE_DIR / name)


def prepare(sample: Sample) -> None:
    if sample.grades.exists() or sample.outputs.exists():
        raise SystemExit("grades or judge outputs exist already: not overwriting the sample")
    source = CaseSource(RUN_REPORT)
    if sample.folder == JUDGE_DIR:
        ids = select(source)
    else:
        used = sample_of(FIRST_SAMPLE).chosen.question_ids
        ids = select(source, NEW_QUOTAS, exclude=used)
    chosen = CalibrationSet(
        run_report=RUN_REPORT.name, rubric_version=RUBRIC_VERSION, question_ids=ids
    )
    sample.folder.mkdir(exist_ok=True)
    sample.set_file.write_text(chosen.model_dump_json(indent=2) + "\n", encoding="utf-8")
    sample.sheet.write_text(render_sheet(source, ids, RUN_REPORT.name), encoding="utf-8")
    sample.template.write_text(render_template(source, ids), encoding="utf-8")
    for question_id in ids:
        group = source.results[question_id].group
        print(question_id, group, "refused" if refused(source, question_id) else "answered")
    print(f"wrote {sample.sheet} and {sample.template}")


def _cases(sample: Sample) -> dict[str, JudgeCase]:
    chosen = sample.chosen
    source = CaseSource(RUN_REPORT.parent / chosen.run_report)
    return {i: source.case(i) for i in chosen.question_ids}


async def _judge(sample: Sample, out: Path, passes: int) -> list[JudgeRecord]:
    """Run the current rubric over the sample; prints counts only, never a judgement."""
    settings = Settings()
    if settings.judge_provider != "cerebras":
        raise SystemExit("set CLAUSECHECK_JUDGE_PROVIDER=cerebras")
    cases = _cases(sample)
    llm, meter = build_judge_llm(settings)
    try:
        failures = await run_passes(
            LLMJudge(llm),
            cases,
            out,
            provider=settings.judge_provider,
            run_report=sample.chosen.run_report,
            passes=passes,
        )
    except BudgetExceededError as exc:
        failures = [f"stopped at the cap: {exc}"]
    records = read_records(out)
    for failure in failures:
        print("FAILED", failure)
    points = [p for r in records for p in r.judgement.key_points]
    print(f"saved {len(records)}/{passes * len(cases)} results to {out}")
    print(
        f"evidence_invalid {sum(p.evidence_invalid for p in points)} of {len(points)} verdicts, "
        f"evidence retries {sum(r.evidence_retries for r in records)}, "
        f"extra calls {sum(r.attempts - 1 for r in records)}"
    )
    print(
        f"tokens in {sum(r.input_tokens for r in records)} "
        f"out {sum(r.output_tokens for r in records)}, "
        f"cost {sum(r.cost_usd for r in records):.4f} USD, "
        f"judge ledger total {meter.session_usd:.4f} USD"
    )
    return records


async def run_judge(sample: Sample) -> None:
    if sample.chosen.rubric_version != RUBRIC_VERSION:
        raise SystemExit("the rubric changed since this sample was prepared")
    records = await _judge(sample, sample.outputs, PASSES)
    print("self-agreement between pass 1 and pass 2:")
    for name, score in self_agreement(records, _cases(sample)).items():
        kappa = "undefined" if score.kappa is None else f"{score.kappa:.2f}"
        print(f"  {name}: raw {score.raw:.2f} kappa {kappa} (n={score.items})")


def compare(sample: Sample) -> None:
    if not sample.grades.exists():
        raise SystemExit(f"fill in {sample.grades} first (copy of {sample.template.name})")
    cases = _cases(sample)
    lines = sample.grades.read_text(encoding="utf-8").splitlines()
    grades = [HumanGrade.model_validate_json(line) for line in lines if line.strip()]
    if sorted(g.question_id for g in grades) != sorted(cases):
        raise SystemExit("human grades do not cover exactly the calibration questions")
    if unfilled := {g.question_id: g.unfilled() for g in grades if g.unfilled()}:
        raise SystemExit(f"unfilled fields: {unfilled}")
    page = render(grades, read_records(sample.outputs), cases)
    (sample.folder / "compare_report.md").write_text(page, encoding="utf-8")
    print(page)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("prepare", "run-judge", "compare", "check-evidence"))
    parser.add_argument("--set", default=FIRST_SAMPLE, help="sample name, e.g. v1 or set2")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    sample = sample_of(args.set)
    if args.command == "run-judge":
        asyncio.run(run_judge(sample))
    elif args.command == "check-evidence":
        # One pass of the current rubric, to see whether quotes hold up. Not for agreement.
        asyncio.run(_judge(sample, EVIDENCE_CHECK, 1))
    elif args.command == "prepare":
        prepare(sample)
    else:
        compare(sample)


if __name__ == "__main__":
    main()
