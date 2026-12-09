"""Qdrant library errors become VectorStoreError, with fixed text and no internal detail."""

import dataclasses

import httpx
import pytest
from qdrant_client import AsyncQdrantClient

from adapters.qdrant_store import QdrantVectorStore
from app.composition import build_container
from app.config import Settings
from events.schema import ErrorEvent
from ports.errors import IndexMissingError, VectorStoreError
from ports.vector_store import VectorPoint
from tests.slice.support import ask, build_pipeline, chat_for

SECRET = "internal-host-7:6333 stack detail"


def _store(handler: httpx.MockTransport) -> QdrantVectorStore:
    return QdrantVectorStore(AsyncQdrantClient(url="http://qdrant:6333", transport=handler))


def _answering(status: int) -> QdrantVectorStore:
    def respond(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json={"status": {"error": SECRET}})

    return _store(httpx.MockTransport(respond))


def _failing(error: Exception) -> QdrantVectorStore:
    def respond(request: httpx.Request) -> httpx.Response:
        raise error

    return _store(httpx.MockTransport(respond))


async def test_a_missing_collection_is_an_index_missing_error_that_cannot_be_retried() -> None:
    with pytest.raises(IndexMissingError) as caught:
        await _answering(404).search("laws", [0.1, 0.2], 3)
    assert str(caught.value) == "Chỉ mục điều luật chưa được nạp."
    assert (caught.value.retryable, caught.value.reason) == (False, "index_missing")


async def test_a_refused_connection_is_unreachable_and_retryable() -> None:
    with pytest.raises(VectorStoreError) as caught:
        await _failing(httpx.ConnectError(SECRET)).search("laws", [0.1], 3)
    assert (caught.value.reason, caught.value.retryable) == ("unreachable", True)
    assert SECRET not in str(caught.value)


async def test_a_timeout_is_reported_as_a_timeout() -> None:
    with pytest.raises(VectorStoreError) as caught:
        await _failing(httpx.ReadTimeout(SECRET)).search("laws", [0.1], 3)
    assert caught.value.reason == "timeout"


async def test_other_http_errors_become_a_generic_failure_without_the_response_body() -> None:
    with pytest.raises(VectorStoreError) as caught:
        await _answering(500).search("laws", [0.1], 3)
    assert caught.value.reason == "failed"
    assert SECRET not in str(caught.value) and caught.value.__cause__ is None


async def test_upsert_delete_and_ensure_collection_wrap_errors_too() -> None:
    store = _failing(httpx.ConnectError(SECRET))
    with pytest.raises(VectorStoreError):
        await store.upsert("laws", [VectorPoint("a", [0.1], {})])
    with pytest.raises(VectorStoreError):
        await store.delete("laws", {"law_id": "x"})
    with pytest.raises(VectorStoreError):
        await store.ensure_collection("laws", 1, "e")


async def test_a_missing_index_ends_a_chat_run_as_a_clear_upstream_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    container = dataclasses.replace(
        build_container(Settings()), pipeline=await build_pipeline(["unused"])
    )

    async def missing(*_: object) -> None:
        raise IndexMissingError

    monkeypatch.setattr(container.pipeline, "run", missing)
    events = await ask(chat_for(container))
    error = events[-1]
    assert isinstance(error, ErrorEvent)
    assert (error.code, error.retryable) == ("upstream_error", False)
    assert error.message == "Dịch vụ xử lý đang gặp sự cố. Vui lòng thử lại."
