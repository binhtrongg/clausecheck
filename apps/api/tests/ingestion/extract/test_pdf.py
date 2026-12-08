"""Tests for reading the PDF: footnote digits split across glyphs are merged."""

from ingestion.extract.pdf import _merge_split_digits


def test_split_digits_are_merged_into_one_footnote_number() -> None:
    # Bug: footnote 22 was drawn as two glyph runs "2" and "2" and read as footnote 2.
    words = [
        {"text": "a)", "size": 14.0, "x0": 113.0, "x1": 120.0},
        {"text": "2", "size": 9.0, "x0": 124.0, "x1": 128.0},
        {"text": "2", "size": 9.0, "x0": 128.5, "x1": 132.5},
        {"text": "Thành", "size": 14.0, "x0": 137.0, "x1": 160.0},
    ]
    merged = _merge_split_digits(words)
    assert [w["text"] for w in merged] == ["a)", "22", "Thành"]
