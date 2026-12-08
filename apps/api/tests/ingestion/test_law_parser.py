"""Regression tests for the law parser. Each test pins a bug found while parsing the real PDF."""

from ingestion.law_parser import clean_title, parse
from ingestion.law_pdf import _merge_split_digits


def _parse(lines: list[str], footnotes: dict[int, str] | None = None):  # type: ignore[no-untyped-def]
    return parse(lines, footnotes or {})


def test_section_resets_when_a_new_chapter_starts() -> None:
    # Bug: "Mục 5" of chapter III was carried into chapter IV.
    lines = [
        "Chương III",
        "HỢP ĐỒNG LAO ĐỘNG",
        "Mục 5",
        "CHO THUÊ LẠI LAO ĐỘNG",
        "Điều 1. A",
        "1. text",
        "Chương IV",
        "GIÁO DỤC NGHỀ NGHIỆP",
        "Điều 2. B",
        "1. text",
    ]
    articles, _, _ = _parse(lines)
    assert articles[0].section == "Mục 5: CHO THUÊ LẠI LAO ĐỘNG"
    assert articles[1].section is None
    assert articles[1].chapter == "Chương IV: GIÁO DỤC NGHỀ NGHIỆP"


def test_multi_line_heading_title_is_joined() -> None:
    # Bug: "Chương XII: BẢO HIỂM XÃ HỘI, BẢO HIỂM Y TẾ," was cut after the first line.
    lines = [
        "Chương XII",
        "BẢO HIỂM XÃ HỘI, BẢO HIỂM Y TẾ,",
        "BẢO HIỂM THẤT NGHIỆP",
        "Điều 1. A",
        "1. text",
    ]
    articles, _, _ = _parse(lines)
    assert articles[0].chapter == "Chương XII: BẢO HIỂM XÃ HỘI, BẢO HIỂM Y TẾ, BẢO HIỂM THẤT NGHIỆP"


def test_footnote_number_glued_to_heading_is_removed() -> None:
    # Bug: "ĐIỀU KHOẢN THI HÀNH66" kept the footnote number in the title.
    assert clean_title("ĐIỀU KHOẢN THI HÀNH66") == "ĐIỀU KHOẢN THI HÀNH"


def test_heading_marker_is_attached_to_next_article() -> None:
    lines = [
        "Chương II",
        "VIỆC LÀM[[FN:7]]",
        "Điều 1. A",
        "1. text",
    ]
    footnotes = {
        7: "Khoản này được bổ sung theo quy định tại khoản 4 Điều 49 của Luật Công nghiệp."
    }
    articles, amendments, unattached = _parse(lines, footnotes)
    assert articles[0].footnote_refs == [7]
    assert articles[0].amendments[0].footnote_no == 7
    assert unattached == []


def test_points_follow_vietnamese_alphabet() -> None:
    # Bug: points were advanced with chr(ord+1), so "đ)" and "g)" were not recognised.
    lines = [
        "Điều 1. A",
        "1. text:",
        "a) one;",
        "b) two;",
        "c) three;",
        "d) four;",
        "đ) five;",
        "e) six;",
        "g) seven.",
    ]
    articles, _, _ = _parse(lines)
    letters = [p.letter for p in articles[0].clauses[0].points]
    assert letters == ["a", "b", "c", "d", "đ", "e", "g"]


def test_out_of_sequence_article_number_is_not_a_heading() -> None:
    lines = [
        "Điều 1. A",
        "1. text",
        "Điều 5. Not next in sequence",
        "1. text",
    ]
    articles, _, _ = _parse(lines)
    assert [a.article_no for a in articles] == [1]
    assert "Điều 5. Not next in sequence" in articles[0].clauses[-1].text


def test_suffixed_clause_follows_its_base_number() -> None:
    lines = [
        "Điều 1. A",
        "1. base",
        "1a. inserted",
        "2. next",
    ]
    articles, _, _ = _parse(lines)
    assert [c.clause_no for c in articles[0].clauses] == ["1", "1a", "2"]


def test_clause_marker_yields_structured_amendment() -> None:
    lines = [
        "Điều 1. Nghỉ thai sản",
        "1. [[FN:44]] Lao động nữ được nghỉ thai sản.",
    ]
    footnotes = {
        44: (
            "Khoản này được sửa đổi, bổ sung theo quy định tại khoản 1 Điều 29 của Luật Dân số "
            "số 113/2025/QH15, có hiệu lực kể từ ngày 01 tháng 7 năm 2026."
        )
    }
    articles, _, _ = _parse(lines, footnotes)
    clause = articles[0].clauses[0]
    assert clause.footnote_refs == [44]
    assert clause.text == "Lao động nữ được nghỉ thai sản."
    assert clause.amendments[0].amending_law == "Luật Dân số số 113/2025/QH15"
    assert clause.amendments[0].effective_dates == ["2026-07-01"]
    assert "Khoản này được sửa đổi" in clause.amendments[0].raw_text


def test_references_to_other_laws_are_excluded() -> None:
    lines = [
        "Điều 1. A",
        "1. Theo Điều 36 của Bộ luật này và khoản 5 Điều 328 của Bộ luật Tố tụng hình sự.",
    ]
    articles, _, _ = _parse(lines)
    assert articles[0].refs == [36]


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
