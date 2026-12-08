"""Composition root: the only place that knows concrete adapter classes."""

from dataclasses import dataclass

from adapters.fakes.embedder import FakeEmbedder
from adapters.fakes.event_sink import RecordingEventSink
from adapters.fakes.file_store import InMemoryFileStore
from adapters.fakes.llm import ScriptedLLM
from adapters.fakes.ocr import FakeOCR
from adapters.fakes.sparse_index import InMemorySparseIndex
from adapters.fakes.vector_store import InMemoryVectorStore
from adapters.no_rerank import NoRerank
from adapters.system_clock import SystemClock
from app.config import Settings
from ports.clock import Clock
from ports.embedder import Embedder
from ports.event_sink import EventSink
from ports.file_store import FileStore
from ports.llm_client import LLMClient
from ports.reranker import Reranker
from ports.sparse_index import SparseIndex
from ports.vector_store import VectorStore
from ports.vision_ocr import VisionOCR


@dataclass(frozen=True)
class Container:
    embedder: Embedder
    reranker: Reranker
    sparse_index: SparseIndex
    vector_store: VectorStore
    llm: LLMClient
    vision_ocr: VisionOCR
    event_sink: EventSink
    clock: Clock
    file_store: FileStore


def build_container(settings: Settings) -> Container:
    """Build every adapter from settings. Settings are validated by Literal types."""
    embedder: Embedder
    if settings.embedder == "fake":
        embedder = FakeEmbedder(dim=settings.embedder_dim)

    reranker: Reranker = NoRerank()
    sparse_index: SparseIndex = InMemorySparseIndex()
    vector_store: VectorStore = InMemoryVectorStore()
    llm: LLMClient = ScriptedLLM(replies=[])
    vision_ocr: VisionOCR = FakeOCR()
    clock: Clock = SystemClock()
    file_store: FileStore = InMemoryFileStore()

    return Container(
        embedder=embedder,
        reranker=reranker,
        sparse_index=sparse_index,
        vector_store=vector_store,
        llm=llm,
        vision_ocr=vision_ocr,
        event_sink=RecordingEventSink(),
        clock=clock,
        file_store=file_store,
    )
