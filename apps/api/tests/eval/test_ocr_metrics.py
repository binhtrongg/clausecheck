"""OCR metrics checked by hand."""

import pytest
from eval.metrics.ocr import score


def test_identical_text_has_no_errors_whatever_the_layout() -> None:
    assert score("Hợp  đồng\nlao động", "Hợp đồng lao động").edits == 0


def test_wrong_marks_count_as_diacritic_errors() -> None:
    result = score("đã nghỉ", "da nghi")
    assert (result.edits, result.diacritic_errors) == (3, 3)
    assert result.cer == pytest.approx(3 / 7)


def test_other_errors_are_not_diacritic_errors() -> None:
    result = score("nghỉ", "ngh1x")
    assert (result.edits, result.diacritic_errors) == (2, 0)
