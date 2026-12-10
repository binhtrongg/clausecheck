"""Run the judge in independent passes, save every result, and measure self-agreement."""

import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel

from eval.judge.agreement import Agreement, agreement
from eval.judge.grades import Overall, overall_of
from eval.judge.identity import JudgeIdentity, ensure_same_judge
from eval.judge.rubric import RUBRIC_VERSION
from ports.errors import BudgetExceededError, PortError
from ports.judge import Judge, JudgeCase, Judgement, JudgeResult

logger = logging.getLogger(__name__)

CATEGORIES = ("behavior_ok", "key_points", "key_points_2", "violations", "citations_ok", "overall")


class JudgeRecord(BaseModel):
    pass_no: int
    question_id: str
    run_report: str
    rubric_version: str
    provider: str
    model: str
    attempts: int
    evidence_retries: int = 0
    input_tokens: int
    output_tokens: int
    cost_usd: float
    seconds: float
    judgement: Judgement
    overall: Overall


def read_records(path: Path) -> list[JudgeRecord]:
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    return [JudgeRecord.model_validate_json(line) for line in lines if line]


@dataclass(frozen=True)
class Graded:
    """What a judgement is of, and who gave it."""

    pass_no: int
    question_id: str
    run_report: str
    provider: str


def record_of(case: JudgeCase, result: JudgeResult, graded: Graded) -> JudgeRecord:
    judged = result.judgement
    points = [(case.key_points[p.index - 1].required, p.verdict) for p in judged.key_points]
    return JudgeRecord(
        pass_no=graded.pass_no,
        question_id=graded.question_id,
        run_report=graded.run_report,
        rubric_version=RUBRIC_VERSION,
        provider=graded.provider,
        model=result.model_id,
        attempts=result.attempts,
        evidence_retries=result.evidence_retries,
        input_tokens=result.input_tokens,
        output_tokens=result.output_tokens,
        cost_usd=result.cost_usd,
        seconds=round(result.seconds, 2),
        judgement=judged,
        overall=overall_of(judged.behavior_ok, points, [v.index for v in judged.violations]),
    )


async def run_passes(
    judge: Judge,
    cases: Mapping[str, JudgeCase],
    out: Path,
    *,
    provider: str,
    run_report: str,
    passes: int = 2,
) -> list[str]:
    """Judge one case at a time, appending as we go so a rerun only does what is missing.

    Returns the failures. Nothing about a judgement is logged: the owner grades blind.
    """
    ensure_same_judge(out, JudgeIdentity(provider, judge.model_id))
    done = {(r.pass_no, r.question_id) for r in read_records(out)}
    failures: list[str] = []
    for pass_no in range(1, passes + 1):
        for question_id, case in cases.items():
            if (pass_no, question_id) in done:
                continue
            try:
                result = await judge.judge(case)
            except BudgetExceededError:
                raise
            except PortError as exc:
                failures.append(f"pass {pass_no} {question_id}: {exc}")
                continue
            record = record_of(case, result, Graded(pass_no, question_id, run_report, provider))
            with out.open("a", encoding="utf-8") as handle:
                handle.write(record.model_dump_json() + "\n")
            logger.info("pass %d %s done in %.1f s", pass_no, question_id, result.seconds)
    return failures


def labels_of(record: JudgeRecord, banned: int) -> dict[str, list[str]]:
    """The judgement as one list of labels per category; `banned` is the must_not_say count."""
    judged = record.judgement
    broken = {v.index for v in judged.violations}
    points = [p.verdict for p in judged.key_points]
    return {
        "behavior_ok": [str(judged.behavior_ok)],
        "key_points": [str(v) for v in points],
        "key_points_2": ["covered" if v == "covered" else "not" for v in points],
        "violations": [str(i in broken) for i in range(1, banned + 1)],
        "citations_ok": [str(judged.citations_ok)],
        "overall": [record.overall],
    }


def self_agreement(
    records: Sequence[JudgeRecord], cases: Mapping[str, JudgeCase]
) -> dict[str, Agreement]:
    by_key = {(r.pass_no, r.question_id): r for r in records}
    first: dict[str, list[str]] = {name: [] for name in CATEGORIES}
    second: dict[str, list[str]] = {name: [] for name in CATEGORIES}
    for question_id, case in cases.items():
        pair = (by_key.get((1, question_id)), by_key.get((2, question_id)))
        if pair[0] is None or pair[1] is None:
            continue
        for target, record in ((first, pair[0]), (second, pair[1])):
            for name, values in labels_of(record, len(case.must_not_say)).items():
                target[name] += values
    return {name: agreement(first[name], second[name]) for name in CATEGORIES if first[name]}
