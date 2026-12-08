"""Word tokenizer for BM25. Needs the "experiments" dependency group (pyvi)."""

import unicodedata

from pyvi import ViTokenizer

from adapters.bm25 import syllables


def words(text: str) -> list[str]:
    """Lowercased words as segmented by pyvi, a multi-syllable word joined with "_"."""
    # Segmented before lowercasing, because capitals are a cue for the segmenter.
    segmented = str(ViTokenizer.tokenize(unicodedata.normalize("NFC", text)))
    return syllables(segmented)
