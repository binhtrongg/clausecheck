"""Choosing the judge by configuration, and keeping two judges' numbers apart."""

import json
from pathlib import Path

import httpx
import pytest
from eval.judge.identity import (
    BASELINE,
    JudgeIdentity,
    JudgeRefused,
    check_frozen,
    ensure_single_judge,
    judge_dir,
    judge_identity,
)
from eval.judge.llm_judge import LLMJudge
from eval.judge.runs import run_passes
from eval.runners import judge_common

from adapters.fakes.llm import ScriptedLLM
from adapters.providers.cerebras import CerebrasLLM
from adapters.providers.chat_completions import ChatCompletionsLLM
from app.config import Settings
from app.providers import build_judge_llm
from ports.errors import RateLimitedError
from ports.judge import JudgeCase, RubricPoint
from ports.llm_client import ChatMessage

OTHER = JudgeIdentity("openai_compatible@local", "m2")


def _settings(**values: object) -> Settings:
    return Settings.model_validate({"judge_ledger_file": None, "cerebras_api_key": "k", **values})


def _local() -> Settings:
    return _settings(
        judge_provider="openai_compatible",
        judge_base_url="http://localhost:9999/v1",
        judge_model="m2",
    )


@pytest.fixture(autouse=True)
def _no_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    for name in ("PROVIDER", "BASE_URL", "MODEL", "API_KEY"):
        monkeypatch.delenv(f"CLAUSECHECK_JUDGE_{name}", raising=False)
    monkeypatch.setitem(Settings.model_config, "env_file", None)


def test_without_configuration_the_judge_is_cerebras_as_before() -> None:
    settings = _settings()
    llm, _ = build_judge_llm(settings)

    assert isinstance(llm, CerebrasLLM)
    assert judge_identity(settings) == BASELINE


async def test_a_paced_run_sees_the_first_429_of_cerebras(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[int] = []

    def limited(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(429, headers={"Retry-After": "7"})

    client = httpx.AsyncClient(transport=httpx.MockTransport(limited))
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: client)
    llm = judge_common.judge_llm(_settings(judge_min_interval_s=0))

    with pytest.raises(RateLimitedError):
        await llm.complete([ChatMessage(role="user", content="u")])

    assert len(calls) == 1


def test_a_local_endpoint_needs_no_key_and_hides_its_address() -> None:
    llm, _ = build_judge_llm(_local())

    assert isinstance(llm, ChatCompletionsLLM)
    assert judge_identity(_local()).id == "openai_compatible@local/m2"


@pytest.mark.parametrize("missing", ["judge_model", "judge_base_url"])
def test_another_endpoint_must_name_its_url_and_model(missing: str) -> None:
    values = {"judge_base_url": "http://127.0.0.1:1/v1", "judge_model": "m"}
    del values[missing]

    with pytest.raises(ValueError, match=missing.upper()):
        _settings(judge_provider="openai_compatible", **values)


def test_another_judge_gets_its_own_directory() -> None:
    base = Path("reports/shipping-judge")

    assert judge_dir(base, BASELINE) == base
    other = judge_dir(base, OTHER)
    assert other != base and other.name.endswith("-judge")


def test_a_directory_with_another_judges_results_is_refused(tmp_path: Path) -> None:
    row = {"provider": BASELINE.provider, "model": BASELINE.model}
    (tmp_path / "r.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")

    ensure_single_judge(tmp_path, BASELINE)
    with pytest.raises(JudgeRefused, match="not mixed"):
        ensure_single_judge(tmp_path, OTHER)


async def test_resuming_a_file_with_another_judge_calls_nothing(tmp_path: Path) -> None:
    out = tmp_path / "r.jsonl"
    out.write_text('{"provider": "cerebras", "model": "gpt-oss-120b"}\n', encoding="utf-8")
    case = JudgeCase("q", "answer", [RubricPoint("ý", True)], [], "a", [], [])

    with pytest.raises(JudgeRefused):
        await run_passes(
            LLMJudge(ScriptedLLM(replies=[])), {"q1": case}, out, provider="p", run_report="r"
        )


@pytest.mark.parametrize(
    ("split", "agent"),
    [
        ("test", None),
        ("heldout_v2", "shipping_v2 profile"),
        ("dev", "shipping profile, planner=False"),
    ],
)
def test_a_frozen_set_needs_the_flag_for_another_judge(split: str, agent: str | None) -> None:
    with pytest.raises(JudgeRefused, match="--allow-new-judge"):
        check_frozen(OTHER, split, agent, allow=False)

    warning = check_frozen(OTHER, split, agent, allow=True)
    assert warning is not None and "KHÔNG so sánh được" in warning
    assert check_frozen(BASELINE, split, agent, allow=False) is None


@pytest.mark.parametrize("agent", [None, "shipping_v2 profile (chưa đo trên test), x"])
def test_other_dev_reports_are_not_frozen(agent: str | None) -> None:
    assert check_frozen(OTHER, "dev", agent, allow=False) is None
