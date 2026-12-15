"""Detect any change to the frozen test set.

The hash covers, for every frozen id, the question without its "split" field, the
label, and the attached documents. TEST_FROZEN.md records the ids and the hash.

    uv run --project apps/api python scripts/golden_freeze.py   # print the current hash
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections.abc import Collection
from pathlib import Path

from golden_models import GOLDEN_DIR, ROOT, Label, Question

FREEZE_FILE_NAME = "TEST_FROZEN.md"
SPLITS = {"", "dev", "test"}
ID_LINE = re.compile(r"^- (q\d+|h[A-E]\d+)$", re.MULTILINE)
HASH_LINE = re.compile(r"^sha256: ([0-9a-f]{64})$", re.MULTILINE)
Row = dict[str, object]


def read_rows(path: Path) -> dict[str, Row]:
    lines = path.read_text(encoding="utf-8").splitlines()
    rows: list[Row] = [json.loads(line) for line in lines if line.strip()]
    return {str(row["id"]): row for row in rows}


def frozen_hash(golden_dir: Path, ids: list[str]) -> str:
    questions = read_rows(golden_dir / "questions.jsonl")
    labels = read_rows(golden_dir / "labels.jsonl")
    digest = hashlib.sha256()
    for item_id in sorted(ids):
        question = {k: v for k, v in questions[item_id].items() if k != "split"}
        attachments = Question.model_validate(question).attachments
        documents = [(golden_dir / name).read_text(encoding="utf-8") for name in attachments]
        record = [question, labels[item_id], documents]
        digest.update(json.dumps(record, ensure_ascii=False, sort_keys=True).encode())
        digest.update(b"\n")
    return digest.hexdigest()


def test_ids(golden_dir: Path, split: str = "test") -> list[str]:
    rows = read_rows(golden_dir / "questions.jsonl")
    return sorted(item_id for item_id, row in rows.items() if row.get("split") == split)


def check_freeze(
    golden_dir: Path,
    *,
    split: str = "test",
    allowed_splits: Collection[str] = SPLITS,
) -> list[str]:
    questions = read_rows(golden_dir / "questions.jsonl")
    failures = [
        f"{item_id}: unknown split {row.get('split')!r}"
        for item_id, row in questions.items()
        if row.get("split", "") not in allowed_splits
    ]
    marked = test_ids(golden_dir, split)
    path = golden_dir / FREEZE_FILE_NAME
    if not path.is_file():
        return failures + ([f"test questions exist without {FREEZE_FILE_NAME}"] if marked else [])
    text = path.read_text(encoding="utf-8")
    frozen = sorted(ID_LINE.findall(text))
    recorded = HASH_LINE.search(text)
    if recorded is None or not frozen:
        return failures + [f"{FREEZE_FILE_NAME}: missing the id list or the sha256 line"]
    if frozen != marked:
        return failures + [f"split=test differs from the frozen ids: {set(frozen) ^ set(marked)}"]
    labels = read_rows(golden_dir / "labels.jsonl")
    failures += [
        f"{item_id}: frozen test label is not verified"
        for item_id in frozen
        if item_id not in labels or not Label.model_validate(labels[item_id]).verified
    ]
    if not failures and frozen_hash(golden_dir, frozen) != recorded.group(1):
        failures.append(f"frozen test set changed; see the change log in {FREEZE_FILE_NAME}")
    return failures


def main() -> int:
    parser = argparse.ArgumentParser(description="Compute the frozen test set hash.")
    parser.add_argument(
        "--dir",
        type=Path,
        default=GOLDEN_DIR,
        help="golden-set directory under the repo, for example eval/golden/heldout_v2",
    )
    parser.add_argument(
        "--split",
        default="",
        help="split name marked as test (default: test for main set, directory name otherwise)",
    )
    args = parser.parse_args()
    golden_dir = (ROOT / args.dir).resolve()
    split = args.split or ("test" if golden_dir == GOLDEN_DIR.resolve() else golden_dir.name)
    print(frozen_hash(golden_dir, test_ids(golden_dir, split)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
