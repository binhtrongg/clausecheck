"""FileStore port: temporary storage for user attachments."""

from typing import Protocol


class FileStore(Protocol):
    async def put(self, key: str, data: bytes) -> None: ...

    async def get(self, key: str) -> bytes:
        """Raise KeyError if the key does not exist."""
        ...

    async def delete(self, key: str) -> None:
        """Delete the key if present; do not raise if it is missing."""
        ...
