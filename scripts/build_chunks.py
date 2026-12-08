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

from ingestion.chunk.chunker import MAX_CHUNK_CHARS, build_chunks
from ingestion.paths import PARSED_DIR, PENDING_AMENDMENTS

LAW_ID = "lao-dong-2019"
SOURCE_URL = (
    "https://congbao.chinhphu.vn/van-ban/van-ban-hop-nhat-so-18-vbhn-vpqh-468971.htm"
)


def main() -> int:
    articles_file = PARSED_DIR / "articles.jsonl"
    if not articles_file.exists():
        print("run scripts/ingest_law.py first", file=sys.stderr)
        return 1
    articles = [
        json.loads(x) for x in articles_file.read_text(encoding="utf-8").splitlines()
    ]

    pending: dict[int, list[dict[str, object]]] = {}
    pending_file = PENDING_AMENDMENTS
    for law in json.loads(pending_file.read_text(encoding="utf-8"))["pending"]:
        for art in law["affected_articles"]:
            pending.setdefault(art["article_no"], []).append(
                {
                    "law_number": law["law_number"],
                    "effective_date": law["effective_date"],
                    "verified": art["verified"],
                }
            )

    chunks = build_chunks(
        articles,
        law_id=LAW_ID,
        source_url=SOURCE_URL,
        pending=pending,
        max_chars=MAX_CHUNK_CHARS,
    )
    with (PARSED_DIR / "chunks.jsonl").open("w", encoding="utf-8") as fh:
        for chunk in chunks:
            fh.write(json.dumps(asdict(chunk), ensure_ascii=False) + "\n")
    print(
        f"chunks: {len(chunks)} from {len(articles)} articles (max {MAX_CHUNK_CHARS} chars)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
