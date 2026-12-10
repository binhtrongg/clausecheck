"""Cross-reference rules: keep references to this law, skip other laws and amendments."""

import pytest

from ingestion.parse.refs import find_refs


def test_find_refs_captures_every_number_in_a_list() -> None:
    # Bug: "các điều 35, 36 và 37 của Bộ luật này" returned no references.
    assert find_refs("Quy định tại các điều 35, 36 và 37 của Bộ luật này.") == [35, 36, 37]
    assert find_refs("theo điều 5 và Điều 6 của Bộ luật này") == [5, 6]


def test_find_refs_skips_other_laws_and_amendment_instructions() -> None:
    assert find_refs("Theo Điều 328 của Bộ luật Tố tụng hình sự.") == []
    assert find_refs("Bãi bỏ khoản 2 Điều 32.") == []
    assert find_refs("Quy định tại khoản 1 Điều 169 của Bộ luật Lao động.") == [169]


def test_find_refs_keeps_an_ordinary_mention_of_amendment() -> None:
    # "sửa đổi" inside an ordinary sentence does not make the reference an amendment target.
    assert find_refs("Việc sửa đổi nội quy theo Điều 118 do doanh nghiệp quyết định.") == [118]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("theo Điều 47 của Bộ luật này", [47]),
        ("quy định tại Điều 47", [47]),
        ("tại khoản 1 Điều 47 của Bộ luật này", [47]),
        ("điểm a khoản 1 Điều 145", [145]),
        ("quy định tại các Điều 40 và 41 của Bộ luật này", [40, 41]),
        ("Điều 41 và Điều 42 của Bộ luật này", [41, 42]),
        ("Điều 36, các điều 42, 44 và khoản 1 Điều 128", [36, 42, 44, 128]),
    ],
)
def test_the_usual_forms_of_a_reference_are_read(text: str, expected: list[int]) -> None:
    assert find_refs(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "Điều 5 của hợp đồng",
        "theo khoản 2 Điều 5 của hợp đồng lao động",
        "Điều 3 của phụ lục hợp đồng",
        "Điều 7 của nội quy lao động",
        "Điều 9 của thỏa ước lao động tập thể",
    ],
)
def test_a_clause_of_someones_document_is_not_a_reference(text: str) -> None:
    assert find_refs(text) == []
