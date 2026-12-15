import json
from pathlib import Path

import pytest
from golden_freeze import FREEZE_FILE_NAME, check_freeze, frozen_hash


def write_rows(path: Path, *rows: dict[str, object]) -> None:
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


def question(split: str = "test", text: str = "hỏi") -> dict[str, object]:
    return {
        "id": "q1",
        "group": "C",
        "status": "keep",
        "question": text,
        "attachments": ["doc.md"],
        "split": split,
    }


def label(verified: bool = True, note: str = "") -> dict[str, object]:
    return {
        "id": "q1",
        "expected_behavior": "answer",
        "expected_articles": [],
        "key_points": [],
        "must_not_say": [],
        "evidence": [],
        "answer_value": None,
        "answer_unit": None,
        "answer_tolerance": None,
        "calc_ref": None,
        "pending_ref": None,
        "confidence": "high",
        "reviewer_notes": note,
        "verified": verified,
        "interpretive": False,
    }


@pytest.fixture
def golden(tmp_path: Path) -> Path:
    write_rows(tmp_path / "questions.jsonl", question())
    write_rows(tmp_path / "labels.jsonl", label())
    (tmp_path / "doc.md").write_text("hợp đồng", encoding="utf-8")
    digest = frozen_hash(tmp_path, ["q1"])
    (tmp_path / FREEZE_FILE_NAME).write_text(f"- q1\n\nsha256: {digest}\n", encoding="utf-8")
    return tmp_path


def test_untouched_frozen_set_passes(golden: Path) -> None:
    assert check_freeze(golden) == []


def test_split_field_is_not_part_of_the_hash(golden: Path) -> None:
    before = frozen_hash(golden, ["q1"])
    write_rows(golden / "questions.jsonl", question(split="dev"))
    assert frozen_hash(golden, ["q1"]) == before
    assert check_freeze(golden)


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("questions.jsonl", json.dumps(question(text="khác")) + "\n"),
        ("labels.jsonl", json.dumps(label(note="sửa")) + "\n"),
        ("doc.md", "hợp đồng đã sửa"),
    ],
)
def test_any_change_to_a_frozen_item_fails(golden: Path, name: str, content: str) -> None:
    (golden / name).write_text(content, encoding="utf-8")
    assert "changed" in check_freeze(golden)[0]


def test_unverified_test_label_fails(golden: Path) -> None:
    write_rows(golden / "labels.jsonl", label(verified=False))
    assert check_freeze(golden) == ["q1: frozen test label is not verified"]


def test_test_questions_need_a_freeze_file(golden: Path) -> None:
    (golden / FREEZE_FILE_NAME).unlink()
    assert check_freeze(golden)


def test_named_heldout_split_and_prefixed_ids_can_be_frozen(tmp_path: Path) -> None:
    heldout = tmp_path / "heldout_v2"
    heldout.mkdir()
    write_rows(
        heldout / "questions.jsonl",
        {**question(split="heldout_v2"), "id": "hC01"},
        {**question(split=""), "id": "hD07", "attachments": []},
    )
    write_rows(
        heldout / "labels.jsonl",
        {**label(), "id": "hC01"},
        {**label(verified=False), "id": "hD07"},
    )
    (heldout / "doc.md").write_text("hợp đồng", encoding="utf-8")
    digest = frozen_hash(heldout, ["hC01"])
    (heldout / FREEZE_FILE_NAME).write_text(f"- hC01\n\nsha256: {digest}\n", encoding="utf-8")
    assert check_freeze(heldout, split="heldout_v2", allowed_splits={"", "heldout_v2"}) == []
