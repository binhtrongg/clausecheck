"""OCR metrics: character error rate and the part of it that is wrong diacritics."""

import unicodedata
from dataclasses import dataclass


@dataclass(frozen=True)
class OcrScore:
    characters: int
    edits: int
    diacritic_errors: int

    @property
    def cer(self) -> float:
        return self.edits / self.characters


def normalize(text: str) -> str:
    """Compare composed characters and ignore layout whitespace."""
    return " ".join(unicodedata.normalize("NFC", text).split())


def _base(char: str) -> str:
    plain = unicodedata.normalize("NFD", char)[0]
    return {"đ": "d", "Đ": "D"}.get(plain, plain)


def _table(reference: str, output: str) -> list[list[int]]:
    rows = [list(range(len(output) + 1))]
    for i, expected in enumerate(reference, start=1):
        row = [i]
        for j, actual in enumerate(output, start=1):
            substitution = rows[i - 1][j - 1] + (expected != actual)
            row.append(min(substitution, rows[i - 1][j] + 1, row[j - 1] + 1))
        rows.append(row)
    return rows


def score(reference: str, output: str) -> OcrScore:
    """Levenshtein distance; a substitution that keeps the base letter is a diacritic error."""
    reference, output = normalize(reference), normalize(output)
    if not reference:
        raise ValueError("empty reference text")
    table = _table(reference, output)
    i, j, diacritics = len(reference), len(output), 0
    while i and j:
        expected, actual = reference[i - 1], output[j - 1]
        if table[i][j] == table[i - 1][j - 1] + (expected != actual):
            diacritics += expected != actual and _base(expected) == _base(actual)
            i, j = i - 1, j - 1
        elif table[i][j] == table[i - 1][j] + 1:
            i -= 1
        else:
            j -= 1
    return OcrScore(len(reference), table[-1][-1], diacritics)
