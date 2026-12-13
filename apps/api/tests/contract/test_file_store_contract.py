"""Contract tests shared by every FileStore adapter. Add new adapters to ADAPTERS."""

from collections.abc import Callable
from pathlib import Path

import pytest

from adapters.fakes.file_store import InMemoryFileStore
from adapters.fakes.s3_client import FakeS3Client
from adapters.local_file_store import LocalFileStore
from adapters.s3_file_store import S3FileStore
from ports.file_store import FileStore

ADAPTERS: dict[str, Callable[[Path], FileStore]] = {
    "memory": lambda _: InMemoryFileStore(),
    "local": LocalFileStore,
    "s3": lambda _: S3FileStore(FakeS3Client(), "bucket", "prefix"),  # type: ignore[arg-type]  # fake has only the 3 calls used
}


@pytest.fixture(params=list(ADAPTERS))
def store(request: pytest.FixtureRequest, tmp_path: Path) -> FileStore:
    return ADAPTERS[request.param](tmp_path)


async def test_put_then_get_round_trips(store: FileStore) -> None:
    await store.put("k", b"data")
    assert await store.get("k") == b"data"


async def test_keys_with_folders_round_trip(store: FileStore) -> None:
    await store.put("docs/d1/original", b"one")
    await store.put("docs/d1/text", b"two")
    assert await store.get("docs/d1/original") == b"one"


async def test_put_replaces(store: FileStore) -> None:
    await store.put("k", b"old")
    await store.put("k", b"new")
    assert await store.get("k") == b"new"


async def test_get_missing_raises_key_error(store: FileStore) -> None:
    with pytest.raises(KeyError):
        await store.get("missing")


async def test_delete_is_idempotent(store: FileStore) -> None:
    await store.put("k", b"data")
    await store.delete("k")
    await store.delete("k")
    with pytest.raises(KeyError):
        await store.get("k")


def test_local_store_refuses_keys_that_leave_its_directory(tmp_path: Path) -> None:
    local = LocalFileStore(tmp_path / "files")
    for key in ("../x", "a/../../x", "/etc/passwd", "a//b", ".hidden"):
        with pytest.raises(ValueError):
            local._path(key)
