"""Build every adapter from settings and hold them together."""

from collections.abc import Callable
from dataclasses import dataclass

from adapters.providers.usage import Caps, UsageMeter
from adapters.queue_event_sink import QueueEventSink
from adapters.system_clock import SystemClock
from agent.answer import AnswerPipeline
from app.composition.ai import build_pipeline
from app.composition.auth import build_identity_provider
from app.composition.guard import build_input_guard
from app.composition.llm_steps import build_step_models
from app.composition.retrieval import RetrievalParts, build_sparse_index
from app.composition.storage import (
    Repositories,
    build_file_store,
    build_repositories,
    build_vector_store,
)
from app.config import Settings
from app.providers import build_embedder, build_llm, build_ocr, build_reranker
from ingestion.index.law_index import collection_name
from ports.clock import Clock
from ports.embedder import Embedder
from ports.event_sink import StreamingEventSink
from ports.file_store import FileStore
from ports.identity_provider import IdentityProvider
from ports.input_guard import InputGuard
from ports.llm_client import ToolLLMClient
from ports.readiness import ReadinessProbe
from ports.reranker import Reranker
from ports.sparse_index import SparseIndex
from ports.vector_store import VectorStore
from ports.vision_ocr import VisionOCR
from retrieval.catalog import ChunkCatalog
from retrieval.search import DenseRetriever


@dataclass(frozen=True)
class Container:
    embedder: Embedder
    reranker: Reranker
    sparse_index: SparseIndex
    vector_store: VectorStore
    llm: ToolLLMClient
    vision_ocr: VisionOCR
    new_event_sink: Callable[[], StreamingEventSink]
    clock: Clock
    file_store: FileStore
    catalog: ChunkCatalog
    collection: str
    pipeline: AnswerPipeline
    meter: UsageMeter
    repositories: Repositories
    identity: IdentityProvider
    # None when neither `input_guard` nor `pii_masking` is on.
    input_guard: InputGuard | None
    readiness: tuple[ReadinessProbe, ...]


def api_caps(settings: Settings) -> Caps:
    """A server never resets a session, so it is capped per run and per day."""
    return Caps(
        settings.max_run_usd,
        session_usd=None,
        daily_neurons=settings.max_daily_neurons,
        daily_usd=settings.max_daily_usd,
    )


def build_container(
    settings: Settings, caps: Caps | None = None, *, persist_ledger: bool = True
) -> Container:
    """Build every adapter from settings. Settings are validated by Literal types."""
    clock = SystemClock()
    caps = caps or Caps(settings.max_run_usd, settings.max_session_usd, settings.max_daily_neurons)
    # A server keeps its daily totals in the database, so it passes persist_ledger=False.
    meter = UsageMeter(clock, caps, settings.usage_ledger_file if persist_ledger else None)
    embedder = build_embedder(settings, meter)
    vector_store, vector_probes = build_vector_store(settings)
    repositories = build_repositories(settings)
    llm = build_llm(settings, meter, clock)
    catalog = ChunkCatalog.load(settings.chunks_file)
    collection = collection_name(settings.collection_prefix, embedder)
    dense = DenseRetriever(
        embedder, vector_store, catalog, collection=collection, law_id=settings.law_id
    )
    reranker = build_reranker(settings, meter)
    sparse_index = build_sparse_index(settings, catalog)
    parts = RetrievalParts(dense, sparse_index, catalog, reranker)
    return Container(
        embedder=embedder,
        reranker=reranker,
        sparse_index=sparse_index,
        vector_store=vector_store,
        llm=llm,
        vision_ocr=build_ocr(settings, meter, clock),
        new_event_sink=QueueEventSink,
        clock=clock,
        file_store=build_file_store(settings),
        catalog=catalog,
        collection=collection,
        pipeline=build_pipeline(
            settings, llm, parts, clock, build_step_models(settings, llm, meter, clock)
        ),
        meter=meter,
        repositories=repositories,
        readiness=(*repositories.probes, *vector_probes),
        identity=build_identity_provider(settings, clock),
        input_guard=build_input_guard(settings),
    )
