"""Mark golden labels as verified, on the project owner's instruction only.

An id is accepted when its label has review_status="ai_checked" or the owner approved
it by name (OWNER_APPROVED_IDS). Nothing is written unless every id is accepted.

    uv run --project apps/api python scripts/mark_verified.py --by NAME --note TEXT ID...
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from golden_models import GOLDEN_DIR, Label, read_jsonl

# Approved by the project owner on 2026-12-09.
OWNER_APPROVED_IDS = frozenset(
    {
        *("q001", "q020", "q026", "q039", "q047", "q051", "q052", "q054", "q063", "q204"),
        *("q206", "q208", "q209", "q211", "q216", "q301", "q302", "q303", "q304", "q310"),
        *("q131", "q212", "q308", "q309"),
    }
)


def rejected_ids(ids: list[str], labels: dict[str, Label]) -> list[str]:
    return [
        label_id
        for label_id in ids
        if label_id not in labels
        or (labels[label_id].review_status != "ai_checked" and label_id not in OWNER_APPROVED_IDS)
    ]


def mark(path: Path, ids: list[str], by: str, note: str, on: date) -> None:
    labels = {label.id: label for label in read_jsonl(path, Label)}
    if rejected := rejected_ids(ids, labels):
        raise ValueError(f"not accepted for verification: {rejected}")
    if not by.strip():
        raise ValueError("the verifier's name is required")
    lines = []
    for line in path.read_text(encoding="utf-8").splitlines():
        # Raw objects are rewritten so that untouched labels keep their exact fields.
        row: dict[str, object] = json.loads(line)
        if row["id"] in ids:
            row |= {
                "verified": True,
                "verified_by": by,
                "verified_at": on.isoformat(),
                "verified_note": note,
            }
        lines.append(json.dumps(row, ensure_ascii=False) + "\n")
    path.write_text("".join(lines), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Mark golden labels as verified.")
    parser.add_argument("ids", nargs="+")
    parser.add_argument("--by", required=True)
    parser.add_argument("--note", required=True)
    arguments = parser.parse_args()
    try:
        mark(GOLDEN_DIR / "labels.jsonl", arguments.ids, arguments.by, arguments.note, date.today())
    except ValueError as error:
        print(f"FAIL  {error}", file=sys.stderr)
        return 1
    print(f"verified {len(arguments.ids)} label(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
