"""The retrieval measurement runs offline end to end with fake adapters."""

from eval.metrics.retrieval import Ranking
from eval.runners.dataset import DevQuestion
from eval.runners.retrieval_flags import VARIANTS, measure
from eval.runners.retrieval_flags_report import StepLatency, changes, render

from app.composition import build_container
from app.config import Settings


def _question(question_id: str, text: str, expected: list[int]) -> DevQuestion:
    return DevQuestion(
        id=question_id,
        group="A",
        question=text,
        has_attachment=False,
        attachments=[],
        expected=expected,
        label_verified=False,
        core=expected,
        roles_reviewed=False,
    )


async def test_every_variant_is_measured_without_an_answer_model() -> None:
    settings = Settings(reranker_provider="none")
    container = build_container(settings, persist_ledger=False)
    # NoRerank stands for the cross-encoder, which `rerank` insists on naming.
    named = settings.model_copy(update={"reranker_provider": "cloudflare"})
    questions = [_question("q1", "Điều 35 quy định gì?", [35])]
    report = await measure(container, named, questions, container.embedder)
    assert [c.variant for c in report.configs] == list(VARIANTS)
    assert report.naming_an_article == ["q1"]
    by_name = {c.variant.name: c for c in report.configs}
    assert by_name["dense+explicit"].rankings[0].ranked[0] == 35
    assert all(c.rerank_fallbacks == 0 for c in report.configs)
    assert "hybrid+rerank+explicit" in render(report)


def test_percentiles_are_nearest_rank() -> None:
    latency = StepLatency.of("rerank", [0.004, 0.001, 0.003, 0.002])
    assert (latency.p50_ms, latency.p95_ms, latency.calls) == (2.0, 4.0, 4)


def test_changes_lists_what_got_better_and_worse() -> None:
    def ranking(question_id: str, ranked: list[int]) -> Ranking:
        return Ranking(id=question_id, group="A", expected=[1], ranked=ranked)

    before = [ranking("a", [2, 1]), ranking("b", [1, 2])]
    after = [ranking("a", [1, 2]), ranking("b", [2, 1])]
    assert changes(before, after, 1) == (["a"], ["b"])
    assert changes(before, after, 5) == ([], [])
    assert changes(before, after, None) == (["a"], ["b"])
