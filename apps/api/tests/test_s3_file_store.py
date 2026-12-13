"""S3FileStore with a fake client: key layout, failures and what is left behind."""

import asyncio
import time

import pytest

from adapters.fakes.s3_client import FakeS3Client
from adapters.s3_file_store import S3FileStore
from ports.file_store import FileStoreError


def store_with(client: FakeS3Client, prefix: str = "") -> S3FileStore:
    return S3FileStore(client, "bucket", prefix)  # type: ignore[arg-type]  # fake has the 3 calls


async def test_prefix_is_put_in_front_of_every_key() -> None:
    client = FakeS3Client()
    store = store_with(client, "/prod/")
    await store.put("users/u1/d1/original", b"x")
    assert ("bucket", "prod/users/u1/d1/original") in client.objects


async def test_without_a_prefix_the_key_is_used_as_it_is() -> None:
    client = FakeS3Client()
    await store_with(client).put("users/u1/d1/text", b"x")
    assert ("bucket", "users/u1/d1/text") in client.objects


@pytest.mark.parametrize("failure", ["timeout", "InternalError", "SlowDown"])
async def test_every_call_reports_a_store_failure_as_file_store_error(failure: str) -> None:
    client = FakeS3Client()
    client.objects[("bucket", "k")] = b"x"
    store = store_with(client)
    client.fail_with = failure
    with pytest.raises(FileStoreError):
        await store.put("k", b"y")
    with pytest.raises(FileStoreError):
        await store.get("k")
    with pytest.raises(FileStoreError):
        await store.delete("k")


async def test_a_failed_put_leaves_the_old_object_alone() -> None:
    client = FakeS3Client()
    store = store_with(client)
    await store.put("k", b"old")
    client.fail_with = "InternalError"
    with pytest.raises(FileStoreError):
        await store.put("k", b"new")
    client.fail_with = None
    assert await store.get("k") == b"old"


async def test_the_error_message_has_no_file_content() -> None:
    client = FakeS3Client()
    client.fail_with = "InternalError"
    with pytest.raises(FileStoreError) as caught:
        await store_with(client).put("k", b"SECRET-CONTRACT-TEXT")
    assert "SECRET" not in str(caught.value)


class SlowS3Client(FakeS3Client):
    """A blocking call, like boto3 waiting on a timeout."""

    def put_object(self, *, Bucket: str, Key: str, Body: bytes) -> None:
        time.sleep(SLOW_CALL_S)
        super().put_object(Bucket=Bucket, Key=Key, Body=Body)


SLOW_CALL_S = 0.3


async def test_a_slow_store_call_does_not_block_the_event_loop() -> None:
    store = store_with(SlowS3Client())
    ticks = 0

    async def ticker() -> None:
        nonlocal ticks
        while True:
            await asyncio.sleep(0.01)
            ticks += 1

    task = asyncio.create_task(ticker())
    await store.put("k", b"x")
    task.cancel()
    # A blocked loop would have run the ticker about once during the 0.3 s call.
    assert ticks >= 10
