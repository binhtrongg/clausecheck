"""Turn parsed articles into retrieval chunks (DESIGN 6.1).

Rule: one article is one chunk. An article longer than MAX_CHUNK_CHARS is split by clause, and
each clause chunk keeps `parent_id` pointing at its article. Every chunk text starts with its
chapter, section and article heading, so a chunk read alone still says where it comes from.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from ingestion.parse.refs import find_refs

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
    source_url: str
    amended_by: list[dict[str, Any]] = field(default_factory=list)
    pending_amendments: list[dict[str, Any]] = field(default_factory=list)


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
    source_url: str,
    pending: Mapping[int, list[dict[str, Any]]] | None = None,
    max_chars: int = MAX_CHUNK_CHARS,
) -> list[Chunk]:
    """Build chunks for every article.

    `pending` maps article_no to notices of adopted but not yet effective amendments that
    change that article (law number, effective date, verified flag).
    A footnote with scope "chapter" applies to every article of its chapter.
    """
    pending = pending or {}
    chapter_amendments: dict[str, list[dict[str, Any]]] = {}
    for art in articles:
        for amend in _amendments(art):
            if amend.get("scope") == "chapter" and art.get("chapter"):
                chapter_amendments.setdefault(art["chapter"], []).append(amend)

    def amended_for(art: Mapping[str, Any], *parts: Mapping[str, Any]) -> list[dict[str, Any]]:
        found: dict[int, dict[str, Any]] = {}
        for obj in parts:
            for amend in _amendments(obj):
                found.setdefault(amend["footnote_no"], amend)
        for amend in chapter_amendments.get(art.get("chapter") or "", []):
            found.setdefault(amend["footnote_no"], amend)
        return list(found.values())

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
            "source_url": source_url,
        }

        if len(whole) <= max_chars or not clauses:
            body = "\n".join([*body_parts, *(_clause_text(c) for c in clauses)])
            chunks.append(
                Chunk(
                    chunk_id=article_id,
                    clause_no=None,
                    text=whole,
                    refs=find_refs(body),  # references come from the body, never the heading
                    amended_by=amended_for(art, *clauses),
                    **common,
                )
            )
            continue

        # Long article: split by clause. Each clause chunk repeats the heading and lead-in.
        for clause in clauses:
            prefix = [heading, *body_parts]
            text = "\n".join([*prefix, _clause_text(clause)])
            clause_no = str(clause["clause_no"])
            chunks.append(
                Chunk(
                    chunk_id=f"{article_id}:{clause_no}",
                    clause_no=clause_no,
                    text=text,
                    refs=find_refs("\n".join([*body_parts, _clause_text(clause)])),
                    amended_by=amended_for(art, clause),
                    **{**common, "parent_id": article_id},
                )
            )
    return chunks
