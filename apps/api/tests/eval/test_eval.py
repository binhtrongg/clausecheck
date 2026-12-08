"""Eval metrics checked by hand, the estimate and the dev-only loader."""

import json
from collections.abc import Sequence
from pathlib import Path

import pytest
from eval.metrics.compare import compare
from eval.metrics.retrieval import Ranking, misses, recall_at_k, reciprocal_rank, summarize
from eval.runners import budget
from eval.runners.dataset import load_dev

from adapters.providers.pricing import TokenPrice


def test_recall_and_reciprocal_rank_by_hand() -> None:
    assert recall_at_k([35, 40], [40, 1, 35], 1) == 0.5
    assert recall_at_k([35, 40], [40, 1, 35], 3) == 1.0
    assert reciprocal_rank([35], [40, 1, 35]) == pytest.approx(1 / 3)
    assert reciprocal_rank([35], [1]) == 0.0
    assert recall_at_k([], [1], 1) is None


def test_questions_without_expected_articles_are_not_scored() -> None:
    rankings = [
        Ranking(id="a", group="A", expected=[1, 2], core=[1], ranked=[1, 3]),
        Ranking(id="e", group="E", expected=[], ranked=[3]),
    ]
    by_group = {s.group: s for s in summarize(rankings, [2])}
    assert by_group["A"].recall == {2: 0.5}
    assert by_group["A"].core_recall == {2: 1.0}
    assert by_group["A"].hit_rate == {2: 1.0}
    assert by_group["E"].recall == {}
    assert by_group["all"].scored == 1
    assert [(m.id, m.missing) for m in misses(rankings, 2)] == [("a", [2])]


def test_estimate_assumes_two_peak_price_calls() -> None:
    price = TokenPrice(input=1.0, output=2.0, peak_multiplier=2.0)
    # Two calls of 1000 input and 1000 output tokens, at twice the price.
    assert budget.llm_estimate(2000, 1000, price) == pytest.approx(0.012)


def test_loader_never_returns_test_questions(tmp_path: Path) -> None:
    questions = [
        {"id": "d", "group": "A", "question": "q", "split": "dev", "status": "keep"},
        # Deliberately incomplete: a test row must not even be parsed beyond its split.
        {"id": "t", "split": "test", "status": "keep"},
    ]
    labels = [{"id": "d", "expected_articles": [{"article": 5}], "verified": False}, {"id": "t"}]
    roles = [{"question_id": "d", "article": 5, "role": "core", "reviewed": True}]
    files: dict[str, Sequence[object]] = {
        "questions": questions,
        "labels": labels,
        "article_roles_dev": roles,
    }
    for name, rows in files.items():
        (tmp_path / f"{name}.jsonl").write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")
    loaded = load_dev(tmp_path)
    assert [(q.id, q.expected, q.core, q.roles_reviewed) for q in loaded] == [("d", [5], [5], True)]


def test_comparison_sorts_questions_by_recall_change() -> None:
    def run(a: list[int], b: list[int]) -> list[Ranking]:
        return [
            Ranking(id="a", group="A", expected=[1], ranked=a),
            Ranking(id="b", group="A", expected=[2], ranked=b),
            Ranking(id="e", group="E", expected=[], ranked=[]),
        ]

    change = compare(run([9], [2]), run([1], [9]), 5)
    assert (change.better, change.same, change.worse) == (["a"], [], ["b"])
