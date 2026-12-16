"""Times and counts every model and provider call of a measured run.

Wrappers around the ports, put in by the runner: the app itself is built as it always is.
Only numbers, step names and error type names are kept, never any text.
"""

import logging
import time
from collections.abc import AsyncIterator, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass

from adapters.cached_embedder import CachedEmbedder
from agent.answer import AnswerPipeline
from agent.resent import REPEATS_MESSAGE
from app.composition import Container
from app.composition.ai import build_pipeline
from app.composition.llm_steps import Step, build_step_models
from app.composition.retrieval import RetrievalParts
from app.config import Settings
from eval.runners.report import AnswerRecord, CallTrace, RepeatTrace, ToolTrace
from ports.embedder import Embedder
from ports.llm_client import (
    CallStats,
    ChatMessage,
    LLMResponse,
    StreamEnd,
    StreamingLLMClient,
    StreamPiece,
    TextChunk,
    ToolLLMClient,
    ToolSpec,
)
from ports.reranker import Reranker, RerankResult
from ports.types import Scored
from ports.vector_store import VectorPoint, VectorStore
from retrieval.search import DenseRetriever

GRAPH_LOGGER = "agent.graph"


class _Repeats(logging.Handler):
    def __init__(self, found: list[RepeatTrace]) -> None:
        super().__init__(logging.INFO)
        self._found = found

    def emit(self, record: logging.LogRecord) -> None:
        if record.msg != REPEATS_MESSAGE or not isinstance(record.args, tuple):
            return
        same, same_chars, earlier, earlier_chars = (int(str(value)) for value in record.args)
        self._found.append(
            RepeatTrace(
                same_round_articles=same,
                same_round_chars=same_chars,
                earlier_rounds_articles=earlier,
                earlier_rounds_chars=earlier_chars,
            )
        )


class RunTracer:
    """What one question's calls took; emptied each time recording starts."""

    def __init__(self) -> None:
        self.calls: list[CallTrace] = []
        self.tools: list[ToolTrace] = []
        self.repeats: list[RepeatTrace] = []
        self._started = time.monotonic()
        self._rounds = 0

    def ms_since_start(self, at: float) -> int:
        return int((at - self._started) * 1000)

    def next_round(self) -> int:
        self._rounds += 1
        return self._rounds

    def tool(self, kind: str, began: float, *, cached: bool = False) -> None:
        self.tools.append(
            ToolTrace(
                kind=kind,
                start_ms=self.ms_since_start(began),
                duration_ms=int((time.monotonic() - began) * 1000),
                cached=cached,
            )
        )

    @contextmanager
    def recording(self) -> Iterator[None]:
        self.calls, self.tools, self.repeats = [], [], []
        self._started, self._rounds = time.monotonic(), 0
        watched = logging.getLogger(GRAPH_LOGGER)
        handler, level = _Repeats(self.repeats), watched.level
        watched.addHandler(handler)
        watched.setLevel(logging.INFO)
        try:
            yield
        finally:
            watched.removeHandler(handler)
            watched.setLevel(level)

    def fill(self, record: AnswerRecord) -> None:
        record.calls = list(self.calls)
        # The steps timed from the events are already there.
        record.tool_traces = [*record.tool_traces, *self.tools]
        record.repeats = list(self.repeats)


@dataclass
class _Call:
    """One model call being timed."""

    tracer: RunTracer
    step: Step
    round: int | None
    began: float
    first_text: float | None = None

    def done(
        self,
        tokens: tuple[int, int] | None = None,
        stats: CallStats | None = None,
        error: str | None = None,
    ) -> None:
        first = self.first_text
        self.tracer.calls.append(
            CallTrace(
                step=self.step,
                round=self.round,
                start_ms=self.tracer.ms_since_start(self.began),
                duration_ms=int((time.monotonic() - self.began) * 1000),
                first_token_ms=stats.first_token_ms if stats else None,
                first_text_ms=None if first is None else int((first - self.began) * 1000),
                input_tokens=tokens[0] if tokens else None,
                output_tokens=tokens[1] if tokens else None,
                cached_tokens=stats.cache_hit_tokens if stats else None,
                reasoning_tokens=stats.reasoning_tokens if stats else None,
                error=error,
            )
        )


class TracedLLM:
    def __init__(self, inner: ToolLLMClient, step: Step, tracer: RunTracer) -> None:
        self._inner = inner
        self._step: Step = step
        self._tracer = tracer
        self.model_id = inner.model_id

    def _start(self, *, planning: bool) -> _Call:
        number = self._tracer.next_round() if planning else None
        return _Call(self._tracer, self._step, number, time.monotonic())

    @staticmethod
    async def _finish(call: _Call, reply: LLMResponse) -> None:
        call.done((reply.input_tokens, reply.output_tokens), reply.stats)

    async def complete(self, messages: Sequence[ChatMessage]) -> LLMResponse:
        call = self._start(planning=False)
        try:
            reply = await self._inner.complete(messages)
        except Exception as exc:
            call.done(error=type(exc).__name__)
            raise
        await self._finish(call, reply)
        return reply

    async def choose_tools(
        self, messages: Sequence[ChatMessage], tools: Sequence[ToolSpec]
    ) -> LLMResponse:
        call = self._start(planning=True)
        try:
            reply = await self._inner.choose_tools(messages, tools)
        except Exception as exc:
            call.done(error=type(exc).__name__)
            raise
        await self._finish(call, reply)
        return reply

    async def stream(self, messages: Sequence[ChatMessage]) -> AsyncIterator[StreamPiece]:
        if not isinstance(self._inner, StreamingLLMClient):
            raise TypeError("this model cannot stream")
        call = self._start(planning=False)
        end: StreamEnd | None = None
        error: str | None = None
        try:
            async for piece in self._inner.stream(messages):
                if isinstance(piece, TextChunk):
                    call.first_text = call.first_text or time.monotonic()
                else:
                    end = piece
                yield piece
        except Exception as exc:
            error = type(exc).__name__
            raise
        finally:
            tokens = (end.input_tokens, end.output_tokens) if end else None
            call.done(tokens, end.stats if end else None, error)


class TracedEmbedder:
    def __init__(self, inner: Embedder, tracer: RunTracer, *, fresh_queries: bool) -> None:
        """`fresh_queries`: ask the provider for every query, so that a run that comes later
        is not faster because an earlier one filled the cache."""
        self._documents = inner
        self._queries: Embedder = inner
        if fresh_queries and isinstance(inner, CachedEmbedder):
            self._queries = inner.uncached
        self._tracer = tracer
        self.model_id = inner.model_id
        self.dim = inner.dim

    async def embed_query(self, text: str) -> list[float]:
        source = self._queries
        cached = isinstance(source, CachedEmbedder) and not source.missing([text])
        began = time.monotonic()
        try:
            return await source.embed_query(text)
        finally:
            self._tracer.tool("embed", began, cached=cached)

    async def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return await self._documents.embed_documents(texts)


class TracedStore:
    def __init__(self, inner: VectorStore, tracer: RunTracer) -> None:
        self._inner = inner
        self._tracer = tracer

    async def ensure_collection(self, name: str, dim: int, embedder_id: str) -> None:
        await self._inner.ensure_collection(name, dim, embedder_id)

    async def upsert(self, collection: str, points: Sequence[VectorPoint]) -> None:
        await self._inner.upsert(collection, points)

    async def search(
        self,
        collection: str,
        vector: Sequence[float],
        top_k: int,
        filters: Mapping[str, object] | None = None,
    ) -> list[Scored]:
        began = time.monotonic()
        try:
            return await self._inner.search(collection, vector, top_k, filters)
        finally:
            self._tracer.tool("qdrant", began)

    async def delete(self, collection: str, filters: Mapping[str, object]) -> int:
        return await self._inner.delete(collection, filters)


class TracedReranker:
    def __init__(self, inner: Reranker, tracer: RunTracer) -> None:
        self._inner = inner
        self._tracer = tracer
        self.model_id = inner.model_id

    async def rerank(self, query: str, docs: Sequence[str], top_n: int) -> list[RerankResult]:
        began = time.monotonic()
        try:
            return await self._inner.rerank(query, docs, top_n)
        finally:
            self._tracer.tool("rerank", began)


@dataclass(frozen=True)
class Traced:
    """A pipeline and the tracer its calls report to."""

    pipeline: AnswerPipeline
    tracer: RunTracer


def traced(container: Container, settings: Settings, *, fresh_queries: bool = False) -> Traced:
    """The pipeline of `settings` over the container's adapters, each call timed."""
    tracer = RunTracer()
    embedder = TracedEmbedder(container.embedder, tracer, fresh_queries=fresh_queries)
    dense = DenseRetriever(
        embedder,
        TracedStore(container.vector_store, tracer),
        container.catalog,
        collection=container.collection,
        law_id=settings.law_id,
    )
    parts = RetrievalParts(
        dense,
        container.sparse_index,
        container.catalog,
        TracedReranker(container.reranker, tracer),
    )
    plain = build_step_models(settings, container.llm, container.meter, container.clock)
    models = plain.wrapped(lambda step, llm: TracedLLM(llm, step, tracer))
    pipeline = build_pipeline(settings, models.planner_round1, parts, container.clock, models)
    return Traced(pipeline, tracer)
