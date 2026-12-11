from adapters.bm25 import BM25Index, syllables
from adapters.pyvi_words import words
from retrieval.catalog import ChunkCatalog, LawChunk
from retrieval.hybrid import SparseRetriever, law_documents, rrf


def test_syllables_normalize_unicode_and_case() -> None:
    decomposed = "Hợp đồng"
    assert syllables(decomposed + ", Điều 36.") == ["hợp", "đồng", "điều", "36"]


def test_words_keep_a_multi_syllable_word_together() -> None:
    assert "hợp_đồng" in words("Người lao động ký hợp đồng.")


async def test_bm25_prefers_the_rarer_term_and_skips_documents_without_any() -> None:
    index = BM25Index(syllables)
    await index.add({"a": "lương lương tháng", "b": "lương thai sản", "c": "nghỉ phép"})
    assert [hit.id for hit in await index.search("lương thai", 5)] == ["b", "a"]


async def test_bm25_forgets_the_old_text_when_an_id_is_added_again() -> None:
    index = BM25Index(syllables)
    await index.add({"a": "lương"})
    await index.add({"a": "phép"})
    assert await index.search("lương", 5) == []
    assert [hit.id for hit in await index.search("phép", 5)] == ["a"]


def test_rrf_rewards_agreement_and_keeps_every_article() -> None:
    fused = [no for no, _ in rrf([[1, 2, 3], [3, 4]], k=60)]
    assert fused == [3, 1, 2, 4]


async def test_sparse_retriever_only_indexes_the_requested_law() -> None:
    chunks = [
        LawChunk(
            chunk_id=law,
            law_id=law,
            article_no=number,
            clause_no=None,
            article_title="t",
            text="lương",
        )
        for number, law in enumerate(("mine", "other"), start=1)
    ]
    catalog = ChunkCatalog(chunks)
    index = BM25Index(syllables, law_documents(catalog, "mine"))
    retriever = SparseRetriever(index, catalog, law_id="mine")
    assert [a.article_no for a in await retriever.search("lương", 5)] == [1]
