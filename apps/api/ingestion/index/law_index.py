"""Embed every law chunk and replace that law's points in the collection."""

from ports.embedder import Embedder
from ports.vector_store import VectorPoint, VectorStore
from retrieval.catalog import ChunkCatalog


def collection_name(prefix: str, embedder: Embedder) -> str:
    """One collection per embedder, so vectors of two models are never mixed."""
    slug = "".join(c if c.isalnum() else "-" for c in embedder.model_id)
    return f"{prefix}__{slug}-{embedder.dim}"


async def index_law(
    catalog: ChunkCatalog,
    embedder: Embedder,
    store: VectorStore,
    *,
    collection: str,
    law_id: str,
) -> int:
    chunks = [chunk for chunk in catalog.chunks if chunk.law_id == law_id]
    if not chunks:
        raise ValueError(f"no chunks for law_id {law_id!r}")
    # Embed before deleting: a provider failure must leave the old index in place.
    vectors = await embedder.embed_documents([chunk.text for chunk in chunks])
    await store.ensure_collection(collection, embedder.dim, embedder.model_id)
    await store.delete(collection, {"law_id": law_id})
    await store.upsert(
        collection,
        [
            VectorPoint(
                id=chunk.chunk_id,
                vector=vector,
                payload={"law_id": chunk.law_id, "article_no": chunk.article_no},
            )
            for chunk, vector in zip(chunks, vectors, strict=True)
        ],
    )
    return len(chunks)
