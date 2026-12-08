"""Contract tests shared by every FileStore adapter. Add new adapters to ADAPTERS."""

from collections.abc import Callable

import pytest

from adapters.fakes.file_store import InMemoryFileStore
from ports.file_store import FileStore

ADAPTERS: list[Callable[[], FileStore]] = [InMemoryFileStore]


@pytest.fixture(params=ADAPTERS, ids=["memory"])
def store(request: pytest.FixtureRequest) -> FileStore:
    factory: Callable[[], FileStore] = request.param
    return factory()


async def test_put_then_get_round_trips(store: FileStore) -> None:
    await store.put("k", b"data")
    assert await store.get("k") == b"data"


async def test_get_missing_raises_key_error(store: FileStore) -> None:
    with pytest.raises(KeyError):
        await store.get("missing")


async def test_delete_is_idempotent(store: FileStore) -> None:
    await store.put("k", b"data")
    await store.delete("k")
    await store.delete("k")
    with pytest.raises(KeyError):
        await store.get("k")
