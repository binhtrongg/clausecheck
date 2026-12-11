"""The one spending cap of the lookup work: paraphrases, embeddings and reranks together."""

from typing import Literal

from adapters.providers.usage import Caps
from app.config import Settings
from eval.lookup.articles import REPO

BUDGET_USD = 0.15
LEDGER = REPO / "data/cache/usage-lookup.json"


def lookup_settings(generator_provider: Literal["fake", "deepseek"] = "fake") -> Settings:
    # Given here so that no environment can point a run at the running Qdrant, and only the
    # paraphrasing may reach a language model.
    return Settings(
        profile="default",
        generator_provider=generator_provider,
        ocr_provider="fake",
        embedder_provider="cloudflare",
        reranker_provider="cloudflare",
        vector_store="memory",
        storage="memory",
        max_run_usd=BUDGET_USD,
        max_session_usd=BUDGET_USD,
        usage_ledger_file=LEDGER,
        # Offline, a slow rerank is waited for: a fallback would measure something else.
        rerank_timeout_s=30.0,
    )


def lookup_caps(settings: Settings) -> Caps:
    return Caps(BUDGET_USD, BUDGET_USD, settings.max_daily_neurons)
