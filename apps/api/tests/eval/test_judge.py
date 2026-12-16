"""Judge parser, agreement numbers, the pass/fail rule and the Cerebras adapter (stubbed)."""

import json
from collections.abc import Sequence
from pathlib import Path

import httpx
import pytest
from eval.judge.agreement import agreement
from eval.judge.cases import CaseSource, default_golden_dir
from eval.judge.grades import overall_of, soft_score
from eval.judge.llm_judge import JudgeParseError, LLMJudge, parse_judgement, unquoted_points
from eval.judge.rubric import user_prompt

from adapters.fakes.clock import FixedClock
from adapters.fakes.llm import ScriptedLLM
from adapters.providers.cerebras import CerebrasLLM
from adapters.providers.http import ProviderHttp
from adapters.providers.pricing import TokenPrice
from adapters.providers.usage import Caps, UsageMeter
from adapters.system_clock import SystemClock
from ports.judge import JudgeCase, RubricPoint
from ports.llm_client import ChatMessage, LLMResponse

CASE = JudgeCase(
    question="q",
    expected_behavior="answer",
    key_points=[RubricPoint("một", True), RubricPoint("hai", False)],
    must_not_say=["cấm"],
    answer="Trả  lời **a**\nrõ ràng",
    citations=[],
    cited_articles=[],
)
REPLY: dict[str, object] = {
    "behavior_ok": True,
    "behavior_reason": "r",
    "key_points": [
        {"index": 2, "verdict": "missing", "evidence": ""},
        {"index": 1, "verdict": "partial", "evidence": "**a**"},
    ],
    "must_not_say_violations": [{"index": 1, "reason": "r"}],
    "citations_ok": False,
    "citations_reason": "r",
}


def test_valid_reply_is_parsed_in_point_order() -> None:
    judgement = parse_judgement(json.dumps(REPLY), CASE)
    assert [p.verdict for p in judgement.key_points] == ["partial", "missing"]
    assert [v.index for v in judgement.violations] == [1]


@pytest.mark.parametrize(
    "change",
    [
        {"behavior_ok": "true"},
        {"overall": "pass"},
        {"key_points": [{"index": 1, "verdict": "covered", "evidence": ""}]},
        {"key_points": [{"index": 1, "verdict": "yes", "evidence": ""}]},
        {"must_not_say_violations": [{"index": 2, "reason": "r"}]},
    ],
)
def test_reply_that_breaks_the_schema_is_rejected(change: dict[str, object]) -> None:
    with pytest.raises(JudgeParseError):
        parse_judgement(json.dumps({**REPLY, **change}), CASE)


async def test_judge_retries_a_bad_reply_twice_then_gives_up_without_quoting_it() -> None:
    result = await LLMJudge(ScriptedLLM(["x", "{}", json.dumps(REPLY)])).judge(CASE)
    assert result.attempts == 3
    with pytest.raises(JudgeParseError) as caught:
        await LLMJudge(ScriptedLLM(["bí mật"] * 3)).judge(CASE)
    assert "bí mật" not in str(caught.value)


async def test_retry_tells_the_model_what_was_wrong() -> None:
    class Recording(ScriptedLLM):
        sizes: list[int] = []

        async def complete(self, messages: Sequence[ChatMessage]) -> LLMResponse:
            self.sizes.append(len(messages))
            return await super().complete(messages)

    llm = Recording(["x", "y", json.dumps(REPLY)])
    await LLMJudge(llm).judge(CASE)
    # The correction replaces the previous one instead of piling up.
    assert llm.sizes == [2, 4, 4]


def test_judge_prompt_marks_required_points() -> None:
    assert "1. (required) một\n2. (bonus) hai" in user_prompt(CASE)


def test_overall_rule() -> None:
    assert overall_of(True, [(True, "partial"), (False, "missing")], []) == "pass"
    assert overall_of(True, [(True, "missing")], []) == "fail"
    assert overall_of(True, [(True, "covered")], [1]) == "fail"
    assert overall_of(False, [(True, "covered")], []) == "fail"


def test_kappa_by_hand() -> None:
    # Observed 3/4; chance = 0.5*0.25 + 0.5*0.75 = 0.5; kappa = (0.75-0.5)/0.5.
    score = agreement(["y", "y", "n", "n"], ["y", "n", "n", "n"])
    assert (score.raw, score.kappa) == (0.75, 0.5)
    assert agreement(["a", "b", "c"], ["a", "b", "c"]).kappa == 1.0
    # Observed 0; chance 0.5; kappa = -1.
    assert agreement(["y", "n"], ["n", "y"]).kappa == -1.0
    assert agreement(["y", "y"], ["y", "y"]).kappa is None


async def test_cerebras_sends_temperature_zero_json_and_records_cost() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert (body["temperature"], body["response_format"]) == (0.0, {"type": "json_object"})
        choice = {"message": {"content": "{}"}, "finish_reason": "stop"}
        usage = {"prompt_tokens": 1_000_000, "completion_tokens": 0}
        return httpx.Response(200, json={"choices": [choice], "usage": usage})

    meter = UsageMeter(FixedClock(SystemClock().now()), Caps(1, 1, 1), None)
    llm = CerebrasLLM(
        ProviderHttp(httpx.AsyncClient(transport=httpx.MockTransport(handler))),
        meter,
        base_url="http://cb",
        model_id="m",
        price=TokenPrice(input=0.35, output=0.75),
        max_output_tokens=9,
        min_interval_s=0,
        json_output=True,
    )
    response = await llm.complete([ChatMessage(role="user", content="x")])
    assert response.cost_usd == pytest.approx(0.35)
    assert meter.run.input_tokens == 1_000_000


def _covered(evidence: str) -> str:
    points = [
        {"index": 1, "verdict": "covered", "evidence": evidence},
        {"index": 2, "verdict": "missing", "evidence": ""},
    ]
    return json.dumps({**REPLY, "key_points": points})


async def test_quote_from_the_answer_is_accepted_whatever_the_whitespace() -> None:
    result = await LLMJudge(ScriptedLLM([_covered("lời **a** rõ")])).judge(CASE)
    assert (result.attempts, result.judgement.key_points[0].verdict) == (1, "covered")


async def test_invented_quote_is_asked_again_then_downgraded() -> None:
    # "một" is the text of the criterion, not of the answer.
    result = await LLMJudge(ScriptedLLM([_covered("một")] * 3)).judge(CASE)
    point = result.judgement.key_points[0]
    assert (result.attempts, result.evidence_retries) == (3, 2)
    assert (point.verdict, point.evidence_invalid, point.rejected_evidence) == (
        "missing",
        True,
        "một",
    )


async def test_second_try_with_a_real_quote_is_kept() -> None:
    result = await LLMJudge(ScriptedLLM([_covered(""), _covered("rõ ràng")])).judge(CASE)
    assert (result.evidence_retries, result.judgement.key_points[0].verdict) == (1, "covered")


def test_soft_score_counts_required_points_only() -> None:
    assert soft_score([(True, "covered"), (True, "partial"), (False, "missing")]) == 0.75
    assert soft_score([(False, "covered")]) is None


@pytest.mark.parametrize(
    ("answer", "evidence", "quoted"),
    [
        ("Căn cứ [Điều 1]. Khi đó phải báo trước.", "- Khi đó phải báo trước.", True),
        ("Có thể; bạn không được tự quyết.", "Bạn không được tự quyết.", True),
        ("- một ý\n- hai ý", "một ý hai ý", True),
        ("1. một ý\n2. hai ý", "hai ý", True),
        ("**Có** phải trả", "**có**  phải\ntrả", True),
        ("không được trả", "được phép trả", False),
        ("lương - thưởng", "lương thưởng", False),
    ],
)
def test_evidence_may_differ_only_in_list_markers_case_and_space(
    answer: str, evidence: str, quoted: bool
) -> None:
    judgement = parse_judgement(_covered(evidence), CASE)
    assert (unquoted_points(judgement, answer) == []) is quoted


def test_case_source_includes_clause_amendments_in_cited_articles(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    golden = tmp_path / "golden"
    golden.mkdir()
    (golden / "questions.jsonl").write_text(
        json.dumps({"id": "q1", "group": "D", "question": "q", "split": "heldout_v2"}) + "\n",
        encoding="utf-8",
    )
    (golden / "labels.jsonl").write_text(
        json.dumps(
            {
                "id": "q1",
                "expected_behavior": "answer",
                "key_points": [{"text": "p", "required": True}],
                "must_not_say": [],
            }
        )
        + "\n",
        encoding="utf-8",
    )
    articles = tmp_path / "articles.jsonl"
    articles.write_text(
        "\n".join(
            [
                json.dumps(
                    {"article_no": 139, "article_title": "Thai sản", "text": "", "clauses": []}
                ),
                json.dumps(
                    {
                        "article_no": 220,
                        "article_title": "Hiệu lực",
                        "text": "Từ 2021.",
                        "clauses": [],
                    }
                ),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    chunks = tmp_path / "chunks.jsonl"
    chunks.write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "chunk_id": "lao-dong-2019:139:1",
                        "law_id": "lao-dong-2019",
                        "article_no": 139,
                        "clause_no": "1",
                        "article_title": "Thai sản",
                        "text": "07 tháng.",
                        "amended_by": [
                            {
                                "amending_law": "Luật Dân số số 113/2025/QH15",
                                "effective_dates": ["2026-07-01"],
                                "scope": "clause",
                            }
                        ],
                    }
                ),
                json.dumps(
                    {
                        "chunk_id": "lao-dong-2019:220",
                        "law_id": "lao-dong-2019",
                        "article_no": 220,
                        "clause_no": None,
                        "article_title": "Hiệu lực",
                        "text": "Từ 2021.",
                        "amended_by": [
                            {
                                "amending_law": "Luật 71/2025/QH15",
                                "effective_dates": ["2026-01-01"],
                                "scope": "chapter",
                            }
                        ],
                    }
                ),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    report = tmp_path / "report.json"
    report.write_text(
        json.dumps(
            {
                "started_at": "2026-12-16T00:00:00Z",
                "config": {
                    "embedder_provider": "none",
                    "embedder_id": "e",
                    "embedder_dim": 0,
                    "generator_provider": "deepseek",
                    "generator_model": "g",
                    "reranker": "none",
                    "vector_store": "none",
                    "top_k": 5,
                    "chunking": "c",
                    "prompt_version": "answer-v4",
                    "git_commit": "abc",
                    "split": "heldout_v2",
                },
                "usage": {
                    "estimated_usd": 0,
                    "cost_usd": 0,
                    "session_usd": 0,
                    "requests": 0,
                    "input_tokens": 0,
                    "output_tokens": 0,
                    "neurons": 0,
                    "neurons_today": 0,
                },
                "stopped_early": None,
                "summary": [],
                "misses": [],
                "results": [
                    {
                        "id": "q1",
                        "group": "D",
                        "expected": [139],
                        "ranked": [139],
                        "label_verified": True,
                        "answer": {
                            "id": "q1",
                            "text": "a [Điều 139, khoản 1]",
                            "citations": ["Điều 139 khoản 1", "Điều 220"],
                            "ungrounded": [],
                            "rejected_text": None,
                            "llm_calls": 1,
                            "input_tokens": 0,
                            "output_tokens": 0,
                            "attachment_ignored": False,
                        },
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr("eval.judge.cases.ARTICLES_FILE", articles)
    source = CaseSource(report, golden_dir=golden, split="heldout_v2", chunks_file=chunks)
    cited = {c.article_no: c.text for c in source.case("q1").cited_articles}
    assert "Amended by Luật Dân số số 113/2025/QH15, effective 2026-07-01" in cited[139]
    assert "Amended by" not in cited[220]
    assert default_golden_dir("heldout_v2").name == "heldout_v2"
    assert default_golden_dir("dev").name == "golden"
