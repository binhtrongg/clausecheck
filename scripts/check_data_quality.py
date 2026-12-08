"""Check the parsed Labour Code for structural and text-quality problems.

Run from the repo root:
    uv run --project apps/api python scripts/check_data_quality.py

Exits 1 when a hard check fails. Warnings are printed but do not fail the run.
"""

from __future__ import annotations

import json
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ARTICLES = ROOT / "data/laws/parsed/articles.jsonl"
EXPECTED_ARTICLES = 220
EXPECTED_CHAPTERS = 17
LEFTOVER = re.compile(r"CÔNG BÁO/Số|\bVBHN-VPQH\b.*\d{4}\s*$")


def main() -> int:
    if not ARTICLES.exists():
        print(f"missing {ARTICLES}; run scripts/ingest_law.py first", file=sys.stderr)
        return 1
    arts = [
        json.loads(line) for line in ARTICLES.read_text(encoding="utf-8").splitlines()
    ]
    failures: list[str] = []
    warnings: list[str] = []

    numbers = [a["article_no"] for a in arts]
    if len(arts) != EXPECTED_ARTICLES:
        failures.append(f"article count {len(arts)} != {EXPECTED_ARTICLES}")
    if numbers != list(range(1, len(numbers) + 1)):
        failures.append("article numbers are not 1..N in order")

    chapters = {a["chapter"] for a in arts if a["chapter"]}
    if len(chapters) != EXPECTED_CHAPTERS:
        failures.append(f"chapter count {len(chapters)} != {EXPECTED_CHAPTERS}")

    for a in arts:
        no = a["article_no"]
        if not a["article_title"].strip():
            failures.append(f"Điều {no}: empty title")
        if not a["clauses"] and not a["text"].strip():
            failures.append(f"Điều {no}: no clauses and no body text")
        for c in a["clauses"]:
            if not c["text"].strip():
                failures.append(f"Điều {no} khoản {c['clause_no']}: empty text")
            for p in c["points"]:
                if not p["text"].strip():
                    failures.append(
                        f"Điều {no} khoản {c['clause_no']} điểm {p['letter']}: empty"
                    )
        if len(a["clauses"]) and [c["clause_no"] for c in a["clauses"]] != list(
            range(1, len(a["clauses"]) + 1)
        ):
            failures.append(f"Điều {no}: clause numbers not sequential")

    for a in arts:
        parts = [a["article_title"], a["text"]] + [c["text"] for c in a["clauses"]]
        blob = " ".join(x for x in parts if x)
        if LEFTOVER.search(blob):
            failures.append(f"Điều {a['article_no']}: page header leaked into text")
        if unicodedata.normalize("NFC", blob) != blob:
            warnings.append(f"Điều {a['article_no']}: text not NFC-normalized")
        if "  " in blob:
            warnings.append(f"Điều {a['article_no']}: double spaces left in text")

    unresolved = sorted(
        {r for a in arts for r in a["refs"] if not 1 <= r <= EXPECTED_ARTICLES}
    )
    if unresolved:
        warnings.append(
            f"references to articles outside 1..{EXPECTED_ARTICLES}: {unresolved}"
        )

    footnoted = sum(1 for a in arts for c in a["clauses"] if c["footnote_refs"])
    print(
        f"articles: {len(arts)}  chapters: {len(chapters)}  clauses: "
        f"{sum(len(a['clauses']) for a in arts)}  clauses with footnote markers: {footnoted}"
    )
    for w in warnings:
        print(f"WARN  {w}")
    for f in failures:
        print(f"FAIL  {f}")
    if failures:
        print(f"{len(failures)} failure(s)")
        return 1
    print("all hard checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
