from datetime import date
from pathlib import Path

import pytest
from check_golden import check_verification
from golden_models import Label, read_jsonl
from mark_verified import mark

TODAY = date(2026, 1, 2)


def make_label(label_id: str, review_status: str | None = None) -> Label:
    return Label.model_validate(
        {
            "id": label_id,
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
            "reviewer_notes": "",
            "verified": False,
            "review_status": review_status,
            "interpretive": False,
        }
    )


def write(tmp_path: Path, *labels: Label) -> Path:
    path = tmp_path / "labels.jsonl"
    path.write_text("".join(x.model_dump_json() + "\n" for x in labels), encoding="utf-8")
    return path


def test_approved_or_ai_checked_ids_are_marked_and_others_untouched(tmp_path: Path) -> None:
    path = write(tmp_path, make_label("q001"), make_label("x1", "ai_checked"), make_label("x2"))
    mark(path, ["q001", "x1"], "owner", "checked", TODAY)
    first, second, third = read_jsonl(path, Label)
    assert (first.verified, first.verified_by, first.verified_at) == (True, "owner", TODAY)
    assert second.verified and second.verified_note == "checked"
    assert not third.verified and third.verified_by is None


@pytest.mark.parametrize("label_id", ["x2", "missing"])
def test_one_rejected_id_leaves_the_file_unchanged(tmp_path: Path, label_id: str) -> None:
    path = write(tmp_path, make_label("q001"), make_label("x2"))
    before = path.read_text(encoding="utf-8")
    with pytest.raises(ValueError, match="not accepted"):
        mark(path, ["q001", label_id], "owner", "checked", TODAY)
    assert path.read_text(encoding="utf-8") == before


def test_verified_label_needs_a_verifier() -> None:
    label = make_label("q001").model_copy(update={"verified": True})
    assert check_verification(label)
    assert check_verification(label.model_copy(update={"verified_by": "owner"})) == []
