from eval.runners.ref_expansion import added_refs, expanded, family

REFS = {1: [9, 2], 2: [8, 9], 7: [100]}


def test_refs_of_the_top_five_are_added_once_best_citing_article_first() -> None:
    assert added_refs([1, 2, 3, 4, 5, 6, 7], REFS, None) == [9, 8]
    assert added_refs([2, 1, 3], REFS, None) == [8, 9]
    assert added_refs([1, 2, 3, 4, 5], REFS, 1) == [9]


def test_expansion_keeps_the_top_five_and_every_dense_article_once() -> None:
    ranked = [1, 2, 3, 4, 5, 9, 6]
    assert expanded(ranked, [9, 8]) == [1, 2, 3, 4, 5, 9, 8, 6]


def test_article_families_follow_the_sections_of_the_code() -> None:
    assert [family(no) for no in (13, 34, 94, 188, 33)] == [
        "hợp đồng (giao kết)",
        "chấm dứt",
        "lương",
        "giải quyết tranh chấp",
        "khác",
    ]
