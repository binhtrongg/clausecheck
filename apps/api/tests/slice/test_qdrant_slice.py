"""Local integration test: the slice on a real Qdrant, with fake embedder and LLM (free).

Start Qdrant first:
  docker compose -f deploy/docker-compose.yml -f deploy/docker-compose.dev.yml up -d qdrant
"""

import uuid

import pytest
from qdrant_client import AsyncQdrantClient

from adapters.fakes.event_sink import RecordingEventSink
from adapters.qdrant_store import QdrantVectorStore
from adapters.system_clock import SystemClock
from app.config import Settings
from events.emitter import RunEmitter
from tests.slice.support import build_pipeline

pytestmark = pytest.mark.integration


async def test_index_retrieve_and_answer_on_qdrant() -> None:
    client = AsyncQdrantClient(url=Settings().qdrant_url)
    name = f"test-slice-{uuid.uuid4().hex}"
    try:
        store = QdrantVectorStore(client)
        await build_pipeline([], store=store, collection=name)
        # Indexing again must replace the points, not duplicate them.
        pipeline = await build_pipeline(["Đúng [Điều 2]."], store=store, collection=name)
        assert (await client.count(name)).count == 3
        emitter = RunEmitter(RecordingEventSink(), SystemClock(), "r1")
        answer = await pipeline.run("hai", emitter)
        assert answer.retrieved[0].article_no == 2
        assert [c.article_no for c in answer.citations] == [2]
    finally:
        await client.delete_collection(name)
