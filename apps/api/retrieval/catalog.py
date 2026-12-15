"""The law chunks on disk, parsed at the boundary and looked up by id."""

from collections.abc import Sequence
from pathlib import Path

from pydantic import BaseModel


class ChunkAmendment(BaseModel):
    """Merged amendment footnote metadata carried by a parsed law chunk."""

    amending_law: str
    effective_dates: tuple[str, ...] = ()
    scope: str = ""


class LawChunk(BaseModel):
    chunk_id: str
    law_id: str
    article_no: int
    clause_no: str | None
    article_title: str
    text: str
    amended_by: tuple[ChunkAmendment, ...] = ()


class _ArticleRefs(BaseModel):
    article_no: int
    refs: list[int]


def load_refs(path: Path) -> dict[int, list[int]]:
    """Which articles each article cites, from the parsed law."""
    lines = path.read_text(encoding="utf-8").splitlines()
    found = [_ArticleRefs.model_validate_json(line) for line in lines if line.strip()]
    return {article.article_no: article.refs for article in found}


class ChunkCatalog:
    def __init__(self, chunks: Sequence[LawChunk]) -> None:
        self.chunks = list(chunks)
        self._by_id = {chunk.chunk_id: chunk for chunk in self.chunks}

    @classmethod
    def load(cls, path: Path) -> "ChunkCatalog":
        lines = path.read_text(encoding="utf-8").splitlines()
        return cls([LawChunk.model_validate_json(line) for line in lines if line.strip()])

    def get(self, chunk_id: str) -> LawChunk:
        if chunk_id not in self._by_id:
            raise KeyError(f"chunk {chunk_id!r} is indexed but not in the catalog: reindex")
        return self._by_id[chunk_id]
