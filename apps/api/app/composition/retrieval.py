"""Compose the retriever from the retrieval flags."""

from dataclasses import dataclass

from adapters.bm25 import BM25Index, Tokenizer, bigrams, bigrams_folded, syllables
from adapters.fakes.sparse_index import InMemorySparseIndex
from app.config import Settings
from ports.reranker import Reranker
from ports.sparse_index import SparseIndex
from retrieval.catalog import ChunkCatalog
from retrieval.explicit import ExplicitArticleRetriever
from retrieval.hybrid import HybridRetriever, SparseRetriever, law_documents
from retrieval.rerank import RerankingRetriever
from retrieval.search import CandidateSource, DenseRetriever, Retriever


@dataclass(frozen=True)
class RetrievalParts:
    dense: DenseRetriever
    sparse_index: SparseIndex
    catalog: ChunkCatalog
    reranker: Reranker


def _tokenizer(settings: Settings) -> Tokenizer:
    if settings.sparse_tokenizer == "word":
        # Imported here on purpose: pyvi is not installed in the production image.
        from adapters.pyvi_words import words

        return words
    simple = {"syllable": syllables, "bigram": bigrams, "bigram_folded": bigrams_folded}
    return simple[settings.sparse_tokenizer]


def build_sparse_index(settings: Settings, catalog: ChunkCatalog) -> SparseIndex:
    """The keyword index, filled here so that the first question does not pay for it."""
    if not (settings.hybrid_search or settings.retrieval_mode == "sparse"):
        return InMemorySparseIndex()
    return BM25Index(_tokenizer(settings), law_documents(catalog, settings.law_id))


def _first_stage(settings: Settings, parts: RetrievalParts) -> CandidateSource:
    if not settings.hybrid_search:
        return parts.dense
    sparse = SparseRetriever(parts.sparse_index, parts.catalog, law_id=settings.law_id)
    return HybridRetriever(
        parts.dense, sparse, candidates=settings.hybrid_candidates, rrf_k=settings.rrf_k
    )


def _ranked(settings: Settings, parts: RetrievalParts) -> Retriever:
    if settings.retrieval_mode == "sparse":
        if settings.hybrid_search or settings.rerank:
            raise ValueError("retrieval_mode=sparse is keyword search alone, without these stages")
        return SparseRetriever(parts.sparse_index, parts.catalog, law_id=settings.law_id)
    source = _first_stage(settings, parts)
    if not settings.rerank:
        return source
    if settings.reranker_provider == "none":
        raise ValueError("rerank needs a reranker: set reranker_provider")
    return RerankingRetriever(
        source,
        parts.reranker,
        candidates=settings.rerank_candidates,
        timeout_s=settings.rerank_timeout_s,
    )


def build_retriever(settings: Settings, parts: RetrievalParts) -> Retriever:
    """With every flag off this is `parts.dense` itself."""
    retriever = _ranked(settings, parts)
    if settings.explicit_article_lookup:
        return ExplicitArticleRetriever(retriever, parts.catalog)
    return retriever
