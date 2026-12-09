"""Composition root: the only place that knows concrete adapter classes."""

from collections.abc import Callable
from dataclasses import dataclass

from qdrant_client import AsyncQdrantClient

from adapters.bm25 import BM25Index, syllables
from adapters.fakes.file_store import InMemoryFileStore
from adapters.fakes.sparse_index import InMemorySparseIndex
from adapters.fakes.vector_store import InMemoryVectorStore
from adapters.providers.usage import Caps, UsageMeter
from adapters.qdrant_store import QdrantVectorStore
from adapters.queue_event_sink import QueueEventSink
from adapters.system_clock import SystemClock
from agent.answer import AnswerPipeline
from agent.rewrite import QueryRewriter
from app.config import Settings
from app.providers import build_embedder, build_llm, build_ocr, build_reranker
from ingestion.index.law_index import collection_name
from ports.clock import Clock
from ports.embedder import Embedder
from ports.event_sink import StreamingEventSink
from ports.file_store import FileStore
from ports.llm_client import LLMClient
from ports.reranker import Reranker
from ports.sparse_index import SparseIndex
from ports.vector_store import VectorStore
from ports.vision_ocr import VisionOCR
from retrieval.catalog import ChunkCatalog
from retrieval.hybrid import HybridRetriever, SparseRetriever
from retrieval.rerank import RerankingRetriever
from retrieval.search import DenseRetriever, Retriever


@dataclass(frozen=True)
class Container:
    embedder: Embedder
    reranker: Reranker
    sparse_index: SparseIndex
    vector_store: VectorStore
    llm: LLMClient
    vision_ocr: VisionOCR
    new_event_sink: Callable[[], StreamingEventSink]
    clock: Clock
    file_store: FileStore
    catalog: ChunkCatalog
    collection: str
    pipeline: AnswerPipeline
    meter: UsageMeter


def _vector_store(settings: Settings) -> VectorStore:
    if settings.vector_store == "memory":
        return InMemoryVectorStore()
    return QdrantVectorStore(AsyncQdrantClient(url=settings.qdrant_url))


def _sparse_index(settings: Settings) -> SparseIndex:
    if settings.retrieval_mode == "dense":
        return InMemorySparseIndex()
    if settings.sparse_tokenizer == "syllable":
        return BM25Index(syllables)
    # Imported here on purpose: pyvi is not installed in the production image.
    from adapters.pyvi_words import words

    return BM25Index(words)


def _retriever(
    settings: Settings,
    dense: DenseRetriever,
    index: SparseIndex,
    catalog: ChunkCatalog,
    reranker: Reranker,
) -> Retriever:
    if settings.reranker_provider != "none":
        if settings.retrieval_mode != "dense":
            raise ValueError("the reranker is only wired to dense retrieval")
        return RerankingRetriever(dense, reranker, candidates=settings.rerank_candidates)
    if settings.retrieval_mode == "dense":
        return dense
    sparse = SparseRetriever(index, catalog, law_id=settings.law_id)
    if settings.retrieval_mode == "sparse":
        return sparse
    return HybridRetriever(
        dense, sparse, candidates=settings.hybrid_candidates, rrf_k=settings.rrf_k
    )


def api_caps(settings: Settings) -> Caps:
    """A server never resets a session, so it is capped per run and per day."""
    return Caps(
        settings.max_run_usd,
        session_usd=None,
        daily_neurons=settings.max_daily_neurons,
        daily_usd=settings.max_daily_usd,
    )


def build_container(settings: Settings, caps: Caps | None = None) -> Container:
    """Build every adapter from settings. Settings are validated by Literal types."""
    clock = SystemClock()
    caps = caps or Caps(settings.max_run_usd, settings.max_session_usd, settings.max_daily_neurons)
    meter = UsageMeter(clock, caps, settings.usage_ledger_file)
    embedder = build_embedder(settings, meter)
    vector_store = _vector_store(settings)
    llm = build_llm(settings, meter, clock)
    catalog = ChunkCatalog.load(settings.chunks_file)
    collection = collection_name(settings.collection_prefix, embedder)
    dense = DenseRetriever(
        embedder, vector_store, catalog, collection=collection, law_id=settings.law_id
    )
    reranker = build_reranker(settings, meter)
    sparse_index = _sparse_index(settings)
    retriever = _retriever(settings, dense, sparse_index, catalog, reranker)
    rewriter = None
    if settings.rewrite_mode != "off":
        rewriter = QueryRewriter(llm, settings.rewrite_mode, settings.rewrite_cache_dir)
    return Container(
        embedder=embedder,
        reranker=reranker,
        sparse_index=sparse_index,
        vector_store=vector_store,
        llm=llm,
        vision_ocr=build_ocr(settings, meter, clock),
        new_event_sink=QueueEventSink,
        clock=clock,
        file_store=InMemoryFileStore(),
        catalog=catalog,
        collection=collection,
        pipeline=AnswerPipeline(retriever, llm, top_k=settings.top_k, rewriter=rewriter),
        meter=meter,
    )
