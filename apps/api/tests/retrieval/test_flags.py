"""The retrieval flags: only shipping_v2 turns one on, and off means plain dense retrieval."""

import pytest

from agent.agentic import AgenticSearch
from app.composition import build_container
from app.config import PROFILES, Profile, Settings
from retrieval.explicit import ExplicitArticleRetriever
from retrieval.hybrid import HybridRetriever
from retrieval.rerank import RerankingRetriever
from retrieval.search import DenseRetriever

FLAGS = ("hybrid_search", "rerank", "explicit_article_lookup")


@pytest.mark.parametrize("profile", ["default", "shipping"])
def test_the_measured_profiles_turn_no_retrieval_flag_on(profile: Profile) -> None:
    assert set(FLAGS).isdisjoint(PROFILES[profile])
    settings = Settings(profile=profile)
    assert [getattr(settings, flag) for flag in FLAGS] == [False] * len(FLAGS)
    container = build_container(settings, persist_ledger=False)
    assert type(container.pipeline.retriever) is DenseRetriever


def test_v2_turns_on_the_article_lookup_alone() -> None:
    assert set(FLAGS) & set(PROFILES["shipping_v2"]) == {"explicit_article_lookup"}
    container = build_container(Settings(profile="shipping_v2"), persist_ledger=False)
    assert isinstance(container.pipeline.retriever, ExplicitArticleRetriever)


@pytest.mark.parametrize(
    ("flags", "expected"),
    [
        ({"hybrid_search": True}, HybridRetriever),
        ({"rerank": True, "reranker_provider": "cloudflare"}, RerankingRetriever),
        ({"explicit_article_lookup": True}, ExplicitArticleRetriever),
    ],
)
def test_each_flag_adds_its_stage_also_under_the_agent(
    flags: dict[str, object], expected: type, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CLAUSECHECK_CLOUDFLARE_ACCOUNT_ID", "test-account")
    monkeypatch.setenv("CLAUSECHECK_CLOUDFLARE_API_TOKEN", "test-token")
    for name, value in flags.items():
        monkeypatch.setenv(f"CLAUSECHECK_{name.upper()}", str(value))
    container = build_container(Settings(profile="shipping"), persist_ledger=False)
    assert isinstance(container.pipeline.retriever, expected)
    assert isinstance(container.pipeline.agent, AgenticSearch)


def test_rerank_without_a_reranker_is_refused() -> None:
    with pytest.raises(ValueError, match="reranker_provider"):
        build_container(Settings(rerank=True, reranker_provider="none"), persist_ledger=False)
