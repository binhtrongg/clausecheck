"""Judge built on an LLMClient: strict JSON parsing with a bounded number of retries."""

import re
import time
import unicodedata
from dataclasses import dataclass, replace

from pydantic import BaseModel, ConfigDict, ValidationError

from eval.judge.rubric import system_prompt, user_prompt
from ports.errors import PortError
from ports.judge import (
    Coverage,
    JudgeCase,
    Judgement,
    JudgeResult,
    PointVerdict,
    Violation,
)
from ports.llm_client import ChatMessage, LLMClient

MAX_PARSE_RETRIES = 2
MAX_EVIDENCE_RETRIES = 2


class JudgeParseError(PortError):
    """The reply is not the required JSON. The message never quotes the reply."""


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class _Point(_Strict):
    index: int
    verdict: Coverage
    evidence: str


class _Violation(_Strict):
    index: int
    reason: str


class _Reply(_Strict):
    behavior_ok: bool
    behavior_reason: str
    key_points: list[_Point]
    must_not_say_violations: list[_Violation]
    citations_ok: bool
    citations_reason: str


def parse_judgement(text: str, case: JudgeCase) -> Judgement:
    try:
        reply = _Reply.model_validate_json(text)
    except ValidationError as exc:
        fields = sorted({".".join(map(str, e["loc"])) or e["type"] for e in exc.errors()})
        raise JudgeParseError(f"invalid reply, problems at: {', '.join(fields)}") from None
    indices = sorted(point.index for point in reply.key_points)
    if indices != list(range(1, len(case.key_points) + 1)):
        raise JudgeParseError("key_points do not cover each point exactly once")
    broken = [v.index for v in reply.must_not_say_violations]
    if len(set(broken)) != len(broken) or not set(broken) <= set(
        range(1, len(case.must_not_say) + 1)
    ):
        raise JudgeParseError("must_not_say_violations has an unknown or repeated index")
    return Judgement(
        behavior_ok=reply.behavior_ok,
        behavior_reason=reply.behavior_reason,
        key_points=[
            PointVerdict(p.index, p.verdict, p.evidence)
            for p in sorted(reply.key_points, key=lambda p: p.index)
        ],
        violations=[Violation(v.index, v.reason) for v in reply.must_not_say_violations],
        citations_ok=reply.citations_ok,
        citations_reason=reply.citations_reason,
    )


# "- ", "* ", "• " or "1. " opening a line: formatting, not wording.
_LIST_MARKER = re.compile(r"(?m)^\s*(?:[-*+•]|\d+[.)])\s+")


def _normalize(text: str) -> str:
    """Ignore the differences a faithful quote may have: list markers, case, whitespace."""
    bare = _LIST_MARKER.sub("", unicodedata.normalize("NFC", text))
    return " ".join(bare.lower().split())


def unquoted_points(judgement: Judgement, answer: str) -> list[int]:
    """Points graded covered or partial whose evidence is not a quote from the answer."""
    haystack = _normalize(answer)
    return [
        p.index
        for p in judgement.key_points
        if p.verdict != "missing"
        and (not _normalize(p.evidence) or _normalize(p.evidence) not in haystack)
    ]


def _downgrade(judgement: Judgement, invalid: list[int]) -> Judgement:
    points = [
        PointVerdict(p.index, "missing", "", True, p.evidence) if p.index in invalid else p
        for p in judgement.key_points
    ]
    return replace(judgement, key_points=points)


def _format_problem(problem: str, case: JudgeCase) -> str:
    return (
        f"Phản hồi chưa đúng dạng ({problem}). Trả lại toàn bộ đối tượng JSON; key_points "
        f"phải có đúng {len(case.key_points)} mục, index từ 1 đến {len(case.key_points)}."
    )


def _evidence_problem(invalid: list[int]) -> str:
    return (
        f"evidence của ý {', '.join(map(str, invalid))} không phải đoạn nguyên văn trong "
        "<answer>. Chấm lại cả câu và trả lại toàn bộ đối tượng JSON: chép đúng từng ký tự "
        "một đoạn trong <answer>, nếu không có đoạn nào nêu ý đó thì verdict là missing."
    )


@dataclass
class _Spent:
    attempts: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0


class LLMJudge:
    def __init__(self, llm: LLMClient) -> None:
        self._llm = llm
        self.model_id = llm.model_id

    async def judge(self, case: JudgeCase) -> JudgeResult:
        started = time.monotonic()
        base = [
            ChatMessage(role="system", content=system_prompt(case)),
            ChatMessage(role="user", content=user_prompt(case)),
        ]
        messages, spent = base, _Spent()
        parsed: Judgement | None = None
        invalid: list[int] = []
        parse_failures = evidence_retries = 0
        while True:
            response = await self._llm.complete(messages)
            spent.attempts += 1
            spent.input_tokens += response.input_tokens
            spent.output_tokens += response.output_tokens
            spent.cost_usd += response.cost_usd or 0.0
            try:
                parsed = parse_judgement(response.text, case)
            except JudgeParseError as exc:
                parse_failures += 1
                if parse_failures > MAX_PARSE_RETRIES:
                    if parsed is None:
                        raise JudgeParseError(
                            f"no valid reply in {spent.attempts} attempts: {exc}"
                        ) from None
                    break
                correction = _format_problem(str(exc), case)
            else:
                invalid = unquoted_points(parsed, case.answer)
                if not invalid or evidence_retries == MAX_EVIDENCE_RETRIES:
                    break
                evidence_retries += 1
                correction = _evidence_problem(invalid)
            # Resending the same request at temperature 0 would repeat the mistake.
            messages = [
                *base,
                ChatMessage(role="assistant", content=response.text),
                ChatMessage(role="user", content=correction),
            ]
        return JudgeResult(
            judgement=_downgrade(parsed, invalid),
            model_id=self.model_id,
            attempts=spent.attempts,
            evidence_retries=evidence_retries,
            input_tokens=spent.input_tokens,
            output_tokens=spent.output_tokens,
            cost_usd=spent.cost_usd,
            seconds=time.monotonic() - started,
        )
