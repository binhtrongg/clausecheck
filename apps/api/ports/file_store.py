"""FileStore port: temporary storage for user attachments."""

from typing import Protocol


class FileStoreError(Exception):
    """The store could not be reached or refused the call (timeout, 5xx, bad credentials).

    A missing key is not this error: get raises KeyError for that. Nothing in the message may
    carry file content.
    """


class FileStore(Protocol):
    async def put(self, key: str, data: bytes) -> None:
        """Raise FileStoreError when the store fails; nothing is left under the key then."""
        ...

    async def get(self, key: str) -> bytes:
        """Raise KeyError if the key does not exist, FileStoreError if the store fails."""
        ...

    async def delete(self, key: str) -> None:
        """Delete the key if present; do not raise if it is missing."""
        ...
