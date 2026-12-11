import unicodedata

from adapters.bm25 import BM25Index, bigrams, bigrams_folded, syllables


def test_bigrams_keep_diacritics_numbers_and_adjacent_pairs() -> None:
    decomposed = unicodedata.normalize("NFD", "Hợp đồng, Điều 36")
    assert bigrams(decomposed) == [
        "hợp",
        "đồng",
        "điều",
        "36",
        "hợp_đồng",
        "đồng_điều",
        "điều_36",
    ]


def test_folded_copies_are_added_beside_the_exact_tokens_and_marked() -> None:
    assert bigrams_folded("Đào tạo") == [
        "đào",
        "tạo",
        "đào_tạo",
        "~dao",
        "~tao",
        "~dao_tao",
    ]


async def test_a_question_without_diacritics_matches_only_with_the_folded_tokenizer() -> None:
    docs = {"a": "tiền lương", "b": "nghỉ phép"}
    assert await BM25Index(bigrams, docs).search("tien luong", 5) == []
    folded = await BM25Index(bigrams_folded, docs).search("tien luong", 5)
    assert [hit.id for hit in folded] == ["a"]


async def test_a_compound_word_outranks_the_same_syllables_apart() -> None:
    docs = {"apart": "việc làm và thử nghiệm", "together": "thử việc và làm nghiệm"}
    assert (await BM25Index(syllables, docs).search("thử việc", 5))[0].score > 0
    ranked = await BM25Index(bigrams, docs).search("thử việc", 5)
    assert [hit.id for hit in ranked] == ["together", "apart"]
