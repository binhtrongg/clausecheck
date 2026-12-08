"""A pipeline over a two-article corpus with fake adapters."""

from adapters.fakes.embedder import FakeEmbedder
from adapters.fakes.llm import ScriptedLLM
from adapters.fakes.vector_store import InMemoryVectorStore
from agent.answer import AnswerPipeline
from ingestion.index.law_index import index_law
from ports.vector_store import VectorStore
from retrieval.catalog import ChunkCatalog, LawChunk
from retrieval.search import DenseRetriever

LAW_ID = "test-law"


def chunk(article_no: int, clause_no: str | None, text: str) -> LawChunk:
    suffix = f":{clause_no}" if clause_no else ""
    return LawChunk(
        chunk_id=f"{LAW_ID}:{article_no}{suffix}",
        law_id=LAW_ID,
        article_no=article_no,
        clause_no=clause_no,
        article_title=f"Tiêu đề {article_no}",
        text=text,
    )


CATALOG = ChunkCatalog([chunk(1, "1", "một-một"), chunk(1, "2", "một-hai"), chunk(2, None, "hai")])


async def build_pipeline(
    replies: list[str], *, store: VectorStore | None = None, collection: str = "laws"
) -> AnswerPipeline:
    embedder = FakeEmbedder()
    store = store or InMemoryVectorStore()
    await index_law(CATALOG, embedder, store, collection=collection, law_id=LAW_ID)
    retriever = DenseRetriever(embedder, store, CATALOG, collection=collection, law_id=LAW_ID)
    return AnswerPipeline(retriever, ScriptedLLM(replies), top_k=2)
