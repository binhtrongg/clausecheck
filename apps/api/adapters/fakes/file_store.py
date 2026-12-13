"""In-memory file store for tests and local development."""


class InMemoryFileStore:
    def __init__(self) -> None:
        self._files: dict[str, bytes] = {}

    async def put(self, key: str, data: bytes) -> None:
        self._files[key] = data

    async def get(self, key: str) -> bytes:
        return self._files[key]

    async def delete(self, key: str) -> None:
        self._files.pop(key, None)

    def keys(self) -> list[str]:
        """For tests: what is stored, to check that nothing is left behind."""
        return list(self._files)
