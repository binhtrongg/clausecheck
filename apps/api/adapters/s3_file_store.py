"""FileStore on an S3-compatible bucket (Cloudflare R2, MinIO, AWS S3: only the endpoint differs).

The client is passed in, so tests use a fake and no network is needed. Calls are blocking
(boto3), so each runs in a thread. A missing key is KeyError; every other failure (timeout, 5xx,
refused credentials) is FileStoreError, and the message never carries file content.
"""

import asyncio
from collections.abc import Callable
from typing import TYPE_CHECKING

from botocore.exceptions import BotoCoreError, ClientError

from ports.file_store import FileStoreError

if TYPE_CHECKING:
    from types_boto3_s3.client import S3Client

_MISSING_CODES = frozenset({"NoSuchKey", "404", "NotFound"})


class S3FileStore:
    def __init__(self, client: "S3Client", bucket: str, prefix: str = "") -> None:
        self._client = client
        self._bucket = bucket
        self._prefix = prefix.strip("/")

    def _object_key(self, key: str) -> str:
        return f"{self._prefix}/{key}" if self._prefix else key

    async def put(self, key: str, data: bytes) -> None:
        # A single PUT is atomic on S3: the object is whole or absent, never half written.
        def operation() -> None:
            self._client.put_object(Bucket=self._bucket, Key=self._object_key(key), Body=data)

        await _run(key, operation)

    async def get(self, key: str) -> bytes:
        def operation() -> bytes:
            reply = self._client.get_object(Bucket=self._bucket, Key=self._object_key(key))
            return reply["Body"].read()

        return await _run(key, operation)

    async def delete(self, key: str) -> None:
        # S3 answers 204 for a key that is not there, which is the idempotence the port asks.
        def operation() -> None:
            self._client.delete_object(Bucket=self._bucket, Key=self._object_key(key))

        await _run(key, operation)


async def _run[T](key: str, operation: Callable[[], T]) -> T:
    try:
        return await asyncio.to_thread(operation)
    except ClientError as exc:
        code = str(exc.response.get("Error", {}).get("Code", "unknown"))
        if code in _MISSING_CODES:
            raise KeyError(key) from None
        raise FileStoreError(f"store refused the call: {code}") from exc
    except BotoCoreError as exc:
        raise FileStoreError(f"store unreachable: {type(exc).__name__}") from exc
