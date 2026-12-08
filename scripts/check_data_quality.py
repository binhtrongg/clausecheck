"""Check the parsed Labour Code (data/laws/parsed) for structural and text problems.

Run from the repo root after scripts/ingest_law.py:
    uv run --project apps/api python scripts/check_data_quality.py

Exits 1 on any failure. Warnings are printed and do not fail the run.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "apps/api"))

from ingestion.check.quality import run_checks
from ingestion.paths import PARSED_DIR


def main() -> int:
    articles_file = PARSED_DIR / "articles.jsonl"
    footnotes_file = PARSED_DIR / "footnotes.jsonl"
    if not articles_file.exists():
        print("run scripts/ingest_law.py first", file=sys.stderr)
        return 1
    articles = [
        json.loads(x) for x in articles_file.read_text(encoding="utf-8").splitlines()
    ]
    footnote_numbers = {
        json.loads(x)["footnote_no"]
        for x in footnotes_file.read_text(encoding="utf-8").splitlines()
    }
    report = run_checks(articles, footnote_numbers)
    for w in report.warnings:
        print(f"WARN  {w}")
    for f in report.failures:
        print(f"FAIL  {f}")
    print(f"{len(articles)} articles, {len(footnote_numbers)} footnotes")
    if not report.ok:
        print(f"{len(report.failures)} failure(s)")
        return 1
    print("all hard checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
