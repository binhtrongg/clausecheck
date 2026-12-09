"""Is Qdrant answering?"""

from qdrant_client import AsyncQdrantClient


class QdrantProbe:
    name = "qdrant"

    def __init__(self, client: AsyncQdrantClient) -> None:
        self._client = client

    async def check(self) -> None:
        await self._client.get_collections()
