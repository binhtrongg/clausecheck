"""Build retrieval chunks from the parsed law and the pending-amendment notices.

Run from the repo root after scripts/ingest_law.py:
    uv run --project apps/api python scripts/build_chunks.py

Output: data/laws/parsed/chunks.jsonl
"""

from __future__ import annotations

import json
import sys
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "apps/api"))

from ingestion.chunker import MAX_CHUNK_CHARS, build_chunks

PARSED = ROOT / "data/laws/parsed"
LAW_ID = "lao-dong-2019"


def main() -> int:
    articles_file = PARSED / "articles.jsonl"
    if not articles_file.exists():
        print("run scripts/ingest_law.py first", file=sys.stderr)
        return 1
    articles = [
        json.loads(x) for x in articles_file.read_text(encoding="utf-8").splitlines()
    ]

    pending: dict[int, list[str]] = {}
    pending_file = ROOT / "data/laws/pending_amendments.json"
    if pending_file.exists():
        for law in json.loads(pending_file.read_text(encoding="utf-8"))["pending"]:
            for art in law["affected_articles"]:
                pending.setdefault(art["article_no"], []).append(law["law_number"])

    chunks = build_chunks(
        articles, law_id=LAW_ID, pending=pending, max_chars=MAX_CHUNK_CHARS
    )
    with (PARSED / "chunks.jsonl").open("w", encoding="utf-8") as fh:
        for chunk in chunks:
            fh.write(json.dumps(asdict(chunk), ensure_ascii=False) + "\n")
    print(
        f"chunks: {len(chunks)} from {len(articles)} articles (max {MAX_CHUNK_CHARS} chars)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
