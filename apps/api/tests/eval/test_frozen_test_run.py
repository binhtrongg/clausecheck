"""The frozen test run refuses to start unless it is exactly the frozen one, and only once."""

import json
from pathlib import Path

import pytest
from eval.runners import shipping_test_run as frozen
from eval.runners.dataset import load_dev, load_frozen_test
from eval.runners.shipping_run import shipping_settings

from app.config import Settings


def measured_settings() -> Settings:
    """The shipping profile as a measurement runs it."""
    return Settings(profile="shipping", auto_title=False)


def test_the_shipping_profile_flags_match_the_frozen_configuration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(frozen, "PROMPT_VERSION", frozen.FROZEN_PROMPT_VERSION)
    assert frozen.deviations(measured_settings()) == []
    assert set(frozen.BEHAVIOUR_NEUTRAL_FLAGS) == {"auto_title"}


def test_a_measurement_with_conversation_naming_on_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(frozen, "PROMPT_VERSION", frozen.FROZEN_PROMPT_VERSION)
    found = frozen.deviations(Settings(profile="shipping"))
    assert len(found) == 1 and found[0].startswith("auto_title")


@pytest.mark.parametrize("planner", [False, True])
def test_the_eval_runner_always_turns_conversation_naming_off(
    planner: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CLAUSECHECK_GENERATOR_PROVIDER", "deepseek")
    monkeypatch.setenv("CLAUSECHECK_EMBEDDER_PROVIDER", "cloudflare")
    monkeypatch.setenv("CLAUSECHECK_AUTO_TITLE", "true")
    assert shipping_settings(planner=planner).auto_title is False


@pytest.mark.parametrize(
    ("override", "name"),
    [
        ({"agentic": False}, "agentic"),
        ({"planner": True}, "planner"),
        ({"tool_step_reasoning": "none"}, "tool_step_reasoning"),
        ({"pii_masking": False}, "pii_masking"),
        ({"retrieval_mode": "sparse"}, "retrieval_mode"),
        ({"hybrid_search": True}, "hybrid_search"),
        ({"rerank": True}, "rerank"),
        ({"explicit_article_lookup": True}, "explicit_article_lookup"),
    ],
)
def test_any_flag_that_is_not_the_frozen_value_is_named(
    override: dict[str, object], name: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(frozen, "PROMPT_VERSION", frozen.FROZEN_PROMPT_VERSION)
    settings = Settings(profile="shipping", auto_title=False, **override)  # type: ignore[arg-type]
    found = frozen.deviations(settings)
    assert len(found) == 1 and found[0].startswith(name)


def test_a_changed_prompt_version_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    assert any("prompt_version" in r for r in frozen.deviations(measured_settings()))
    monkeypatch.setattr(frozen, "PROMPT_VERSION", "answer-v5")
    assert any("prompt_version" in r for r in frozen.deviations(measured_settings()))


def test_a_second_run_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(frozen, "PROMPT_VERSION", frozen.FROZEN_PROMPT_VERSION)
    monkeypatch.setattr(frozen, "REPORTS_DIR", tmp_path)
    monkeypatch.setattr(frozen, "tree_is_clean", lambda: True)
    assert frozen.refusals(measured_settings()) == []
    (tmp_path / "test-shipping-frozen-20261210T000000Z.jsonl").write_text("{}", encoding="utf-8")
    assert "a test run exists already" in frozen.refusals(measured_settings())[0]


def test_a_dirty_tree_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(frozen, "PROMPT_VERSION", frozen.FROZEN_PROMPT_VERSION)
    monkeypatch.setattr(frozen, "REPORTS_DIR", tmp_path)
    monkeypatch.setattr(frozen, "tree_is_clean", lambda: False)
    assert "uncommitted" in frozen.refusals(measured_settings())[0]


def write_golden(folder: Path) -> None:
    rows = [
        {"id": "d1", "group": "A", "question": "dev", "split": "dev", "status": "keep"},
        {"id": "t1", "group": "A", "question": "test", "split": "test", "status": "keep"},
        {"id": "t2", "group": "E", "question": "test e", "split": "test", "status": "keep"},
    ]
    (folder / "questions.jsonl").write_text(
        "\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8"
    )
    labels = [
        {"id": "d1", "expected_articles": [{"article": 1}], "verified": False},
        {"id": "t1", "expected_articles": [{"article": 2}], "verified": True},
        {"id": "t2", "expected_articles": [], "verified": True},
    ]
    (folder / "labels.jsonl").write_text(
        "\n".join(json.dumps(r) for r in labels) + "\n", encoding="utf-8"
    )
    role = {"question_id": "d1", "article": 1, "role": "core", "reviewed": False}
    (folder / "article_roles_dev.jsonl").write_text(json.dumps(role) + "\n", encoding="utf-8")


def test_the_two_splits_never_mix(tmp_path: Path) -> None:
    write_golden(tmp_path)
    assert [q.id for q in load_dev(tmp_path)] == ["d1"]
    test = load_frozen_test(tmp_path)
    assert [q.id for q in test] == ["t1", "t2"]
    assert test[0].expected == [2] and test[0].core == []
