"""Cross-reference rules: keep references to this law, skip other laws and amendments."""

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
