"""The existing scoring command with a judge other than the one behind the published numbers."""

import asyncio
from pathlib import Path

import pytest
from eval.runners import oracle_score, shipping_score

from adapters.providers.usage import Caps, UsageMeter
from adapters.system_clock import SystemClock
from app.config import Settings
from tests.eval.judge_support import JudgeModel, write_report


@pytest.fixture(autouse=True)
def _local_judge(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setitem(Settings.model_config, "env_file", None)
    monkeypatch.setenv("CLAUSECHECK_JUDGE_PROVIDER", "openai_compatible")
    monkeypatch.setenv("CLAUSECHECK_JUDGE_BASE_URL", "http://127.0.0.1:1/v1")
    monkeypatch.setenv("CLAUSECHECK_JUDGE_MODEL", "m2")
    for module in (shipping_score, oracle_score):
        monkeypatch.setattr(module, "REPORTS", tmp_path)
    monkeypatch.setattr(shipping_score, "JUDGE_DIR", tmp_path / "shipping-judge")
    meter = UsageMeter(SystemClock(), Caps(1, 1, 1), None)
    monkeypatch.setattr(shipping_score, "build_judge_llm", lambda s: (JudgeModel(), meter))


def test_the_test_split_is_not_regraded_without_the_flag(tmp_path: Path) -> None:
    name = write_report(tmp_path, split="test")

    with pytest.raises(SystemExit, match="--allow-new-judge"):
        asyncio.run(shipping_score.run(name, None, "test"))

    assert [p.name for p in tmp_path.iterdir()] == [name]


def test_another_judge_writes_beside_the_baseline_not_over_it(tmp_path: Path) -> None:
    name = write_report(tmp_path, count=2)

    page = asyncio.run(shipping_score.run(name, None))

    assert page.file_name == "answers.openai_compatible_local_m2.md"
    assert page.text.startswith("Judge: `openai_compatible@local/m2`")
    assert not (tmp_path / "shipping-judge").exists()
    assert len(list(tmp_path.glob("shipping-*-judge/answers.jsonl"))) == 1
