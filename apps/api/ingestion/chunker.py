"""Turn parsed articles into retrieval chunks (DESIGN 6.1).

Rule: one article is one chunk. An article longer than MAX_CHUNK_CHARS is split by clause, and
each clause chunk keeps `parent_id` pointing at its article. Every chunk text starts with its
chapter, section and article heading, so a chunk read alone still says where it comes from.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from ingestion.law_parser import find_refs

# Starting point, not a tuned value: 29 of 220 articles exceed this counting the heading.
# Revisit with the retrieval eval (DESIGN 6.4), do not tune on the test set.
MAX_CHUNK_CHARS = 1500


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    law_id: str
    article_no: int
    clause_no: str | None
    parent_id: str | None
    chapter: str | None
    section: str | None
    article_title: str
    text: str
    refs: list[int]
    amended_by: list[dict[str, Any]] = field(default_factory=list)
    pending_amendments: list[str] = field(default_factory=list)


def _heading(article: Mapping[str, Any]) -> str:
    parts = [article.get("chapter"), article.get("section")]
    head = "\n".join(p for p in parts if p)
    title = f"Điều {article['article_no']}. {article['article_title']}"
    return f"{head}\n{title}" if head else title


def _amendments(obj: Mapping[str, Any]) -> list[dict[str, Any]]:
    return list(obj.get("amendments", []))


def _clause_text(clause: Mapping[str, Any]) -> str:
    parts = [f"{clause['clause_no']}. {clause['text']}"]
    parts.extend(f"{p['letter']}) {p['text']}" for p in clause["points"])
    return "\n".join(parts)


def build_chunks(
    articles: Sequence[Mapping[str, Any]],
    *,
    law_id: str,
    pending: Mapping[int, list[str]] | None = None,
    max_chars: int = MAX_CHUNK_CHARS,
) -> list[Chunk]:
    """Build chunks for every article. `pending` maps article_no to the law numbers of
    adopted but not yet effective amendments that change that article."""
    pending = pending or {}
    chunks: list[Chunk] = []
    for art in articles:
        no = int(art["article_no"])
        article_id = f"{law_id}:{no}"
        heading = _heading(art)
        clauses = list(art["clauses"])
        body_parts = [art["text"]] if art["text"] else []
        whole = "\n".join([heading, *body_parts, *(_clause_text(c) for c in clauses)])
        common: dict[str, Any] = {
            "law_id": law_id,
            "article_no": no,
            "parent_id": None,
            "chapter": art.get("chapter"),
            "section": art.get("section"),
            "article_title": art["article_title"],
            "pending_amendments": list(pending.get(no, [])),
        }

        if len(whole) <= max_chars or not clauses:
            body = "\n".join([*body_parts, *(_clause_text(c) for c in clauses)])
            chunks.append(
                Chunk(
                    chunk_id=article_id,
                    clause_no=None,
                    text=whole,
                    refs=find_refs(body),  # references come from the body, never the heading
                    amended_by=_amendments(art) + [a for c in clauses for a in _amendments(c)],
                    **common,
                )
            )
            continue

        # Long article: split by clause. Article-level text goes with the first clause chunk.
        for i, clause in enumerate(clauses):
            prefix = [heading, *body_parts] if i == 0 else [heading]
            text = "\n".join([*prefix, _clause_text(clause)])
            clause_no = str(clause["clause_no"])
            chunks.append(
                Chunk(
                    chunk_id=f"{article_id}:{clause_no}",
                    clause_no=clause_no,
                    text=text,
                    refs=find_refs("\n".join([*prefix[1:], _clause_text(clause)])),
                    amended_by=_amendments(art) + _amendments(clause),
                    **{**common, "parent_id": article_id},
                )
            )
    return chunks
