"""Index the law with the configured adapters: `uv run python -m ingestion.index`."""

import asyncio
import logging

from app.composition import build_container
from app.config import Settings
from ingestion.index.law_index import index_law

logger = logging.getLogger("ingestion.index")


async def main() -> None:
    logging.basicConfig(level=logging.INFO)
    settings = Settings()
    if settings.vector_store == "memory":
        raise SystemExit("vector_store=memory would be lost on exit; use qdrant")
    container = build_container(settings)
    count = await index_law(
        container.catalog,
        container.embedder,
        container.vector_store,
        collection=container.collection,
        law_id=settings.law_id,
    )
    logger.info(
        "indexed %d chunks into %s, cost %.6f USD, %.1f neurons",
        count,
        container.collection,
        container.meter.run.cost_usd,
        container.meter.run.neurons,
    )


if __name__ == "__main__":
    asyncio.run(main())
