"""Extract and parse the consolidated Labour Code from the official PDF.

Run from the repo root:
    uv run --project apps/api python scripts/ingest_law.py

Input:  data/laws/raw/18-vbhn-vpqh-2026.pdf (unmodified official file, see SOURCE.md)
Output: data/laws/parsed/articles.jsonl   one article per line, with clauses, points,
                                           footnote_refs and amendments
        data/laws/parsed/footnotes.jsonl  every footnote text and its amendment record
        data/laws/parsed/body.txt         cleaned body lines, markers kept as [[FN:n]]

The parser lives in apps/api/ingestion so that the tests exercise the same code.
"""

from __future__ import annotations

import json
import sys
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "apps/api"))

from ingestion.law_parser import parse
from ingestion.law_pdf import read_pdf

RAW_PDF = ROOT / "data/laws/raw/18-vbhn-vpqh-2026.pdf"
OUT_DIR = ROOT / "data/laws/parsed"


def main() -> int:
    if not RAW_PDF.exists():
        print(f"missing source file: {RAW_PDF}", file=sys.stderr)
        return 1
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    content = read_pdf(RAW_PDF)
    articles, amendments, unattached = parse(content.body_lines, content.footnotes)
    by_no = {a.footnote_no: a for a in amendments}

    with (OUT_DIR / "articles.jsonl").open("w", encoding="utf-8") as fh:
        for art in articles:
            fh.write(json.dumps(asdict(art), ensure_ascii=False) + "\n")

    with (OUT_DIR / "footnotes.jsonl").open("w", encoding="utf-8") as fh:
        for number in sorted(content.footnotes):
            amend = by_no.get(number)
            record = {
                "footnote_no": number,
                "text": content.footnotes[number],
                "amendment": asdict(amend) if amend else None,
            }
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")

    (OUT_DIR / "body.txt").write_text(
        "\n".join(content.body_lines) + "\n", encoding="utf-8"
    )

    print(f"articles: {len(articles)}")
    print(f"footnotes: {len(content.footnotes)}  amendments: {len(amendments)}")
    print(f"footnotes not attached to any article: {unattached or 'none'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
