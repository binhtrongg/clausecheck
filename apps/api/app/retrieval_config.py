"""Settings of the retrieval stages that are measured but off by default (part of Settings)."""

from typing import Literal

from pydantic import Field

from app.judge_config import JudgeSettings


class RetrievalSettings(JudgeSettings):
    # Three stages around dense retrieval, each with its own flag and all off by default:
    # keyword search fused with dense, a cross-encoder, and a lookup of the articles named.
    hybrid_search: bool = False
    rerank: bool = False
    # In no profile: under the agent it reads the planner's search query, not the user's
    # question, so it is not yet reliable (docs/rag-decision-log.md).
    explicit_article_lookup: bool = False

    # "sparse" is keyword search alone, kept for ablation.
    retrieval_mode: Literal["dense", "sparse"] = "dense"
    sparse_index: Literal["memory"] = "memory"
    sparse_tokenizer: Literal["syllable", "word", "bigram", "bigram_folded"] = "bigram"
    hybrid_candidates: int = Field(default=50, gt=0)  # articles taken from each ranking
    rrf_k: int = Field(default=60, gt=0)

    # Picks the adapter that `rerank` uses.
    reranker_provider: Literal["none", "cloudflare"] = "none"
    reranker_base_url: str = "https://api.cloudflare.com/client/v4/accounts/{account_id}/ai"
    reranker_model: str = "@cf/baai/bge-reranker-base"
    rerank_candidates: int = Field(default=20, gt=0)  # articles the cross-encoder reads
    # After this long the ranking from before reranking is used.
    rerank_timeout_s: float = Field(default=3.0, gt=0)
