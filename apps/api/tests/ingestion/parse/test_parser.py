"""Regression tests for the law parser. Each test pins a bug found while parsing the real PDF."""

from ingestion.parse.model import Amendment, Article
from ingestion.parse.parser import clean_title, parse


def _parse(
    lines: list[str], footnotes: dict[int, str] | None = None
) -> tuple[list[Article], list[Amendment], list[int]]:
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


def test_article_title_wrapped_onto_next_line_is_kept_whole() -> None:
    # Bug: "Điều 36" kept only "...của người sử" and put "dụng lao động" into the body.
    lines = [
        "Điều 1. Quyền đơn phương chấm dứt hợp đồng lao động của người sử",
        "dụng lao động",
        "1. Người sử dụng lao động có quyền đơn phương chấm dứt.",
    ]
    articles, _, _ = _parse(lines)
    assert articles[0].article_title == (
        "Quyền đơn phương chấm dứt hợp đồng lao động của người sử dụng lao động"
    )
    assert articles[0].text == ""


def test_quoted_provision_of_another_law_is_kept_as_text_not_structure() -> None:
    # Bug: clauses quoted from the amended social insurance law became clauses 2-4 of Điều 219.
    lines = [
        "Điều 1. Sửa đổi một số điều của các luật",
        "1. Sửa đổi, bổ sung một số điều của Luật Bảo hiểm xã hội:",
        "a) Sửa đổi, bổ sung Điều 54 như sau:",
        "“Điều 54. Điều kiện hưởng lương hưu",
        "1. Người lao động quy định tại khoản 1 Điều 2 của Luật này.",
        "2. Điều kiện khác.”;",
        "2. Sửa đổi, bổ sung Điều 32 của Bộ luật Tố tụng dân sự.",
    ]
    articles, _, _ = _parse(lines)
    art = articles[0]
    assert [c.clause_no for c in art.clauses] == ["1", "2"]
    assert art.clauses[1].text == "Sửa đổi, bổ sung Điều 32 của Bộ luật Tố tụng dân sự."
    assert "Điều 54. Điều kiện hưởng lương hưu" in art.clauses[0].points[0].text
    assert art.refs == []  # "Điều 54" and "Điều 32" name another law's provisions


def test_wrapped_title_line_starting_with_a_number_is_kept() -> None:
    # Bug: "Điều 147" lost "15 tuổi đến chưa đủ 18 tuổi" because the line starts with a digit.
    lines = [
        "Điều 1. Công việc cấm sử dụng người lao động từ đủ",
        "15 tuổi đến chưa đủ 18 tuổi",
        "1. Cấm sử dụng người lao động làm các việc nặng.",
    ]
    articles, _, _ = _parse(lines)
    assert articles[0].article_title == (
        "Công việc cấm sử dụng người lao động từ đủ 15 tuổi đến chưa đủ 18 tuổi"
    )
    assert [c.clause_no for c in articles[0].clauses] == ["1"]


def test_references_to_other_laws_are_excluded() -> None:
    lines = [
        "Điều 1. A",
        "1. Theo Điều 36 của Bộ luật này và khoản 5 Điều 328 của Bộ luật Tố tụng hình sự.",
    ]
    articles, _, _ = _parse(lines)
    assert articles[0].refs == [36]
