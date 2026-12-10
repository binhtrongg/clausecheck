"""Cross-references and amendment records for the parsed law."""

from __future__ import annotations

import re
from collections.abc import Mapping

from ingestion.parse.model import Amendment

# Text between “ and ” is a provision of another law quoted in an amendment: its numbers
# are not references of this law.
QUOTED = re.compile(r"“[^”]*”")
# "Điều 36", "điều 35, 36 và 37": a reference may list several article numbers.
CROSS_REF = re.compile(
    r"(?:Điều|điều)\s+(\d+(?:\s*(?:,|và|hoặc)\s*\d+)*)"
    r"((?:\s+(?:của|trong)\s+(?:Bộ luật|Luật)[^,;:.]*)?)"
)
# "Điều 5 của hợp đồng" is a clause of someone's document, not an article of the law.
NOT_LAW = re.compile(r"\s+của\s+(?:hợp đồng|phụ lục|nội quy|thỏa ước|quy chế)", re.IGNORECASE)
# "of this Code" or "of the Labour Code" in the tail of a reference marks it as internal.
INTERNAL_MARK = re.compile(r"này|Lao động")
# A reference that directly follows an amendment instruction names the target in another
# law: "Sửa đổi, bổ sung Điều 54 như sau", "Bãi bỏ khoản 2 Điều 32".
AMEND_INSTRUCTION = re.compile(r"^\s*(?:[a-zđ]\)\s*)?(?:Sửa đổi|Bổ sung|Bãi bỏ)", re.IGNORECASE)
AMENDING_LAW = re.compile(
    r"((?:Bộ luật|Luật|Nghị quyết|Nghị định) [^,]*? số\s+\d+/\d{4}/[A-Za-z0-9\-]+)"
)
EFFECTIVE = re.compile(
    r"có hiệu lực (?:thi hành )?kể từ ngày (\d{1,2}) tháng (\d{1,2}) năm (\d{4})"
)


def find_refs(text: str) -> list[int]:
    """Article numbers this text cites in this law (other laws and quotes are skipped)."""
    outside_quotes = QUOTED.sub(" ", text)
    found: set[int] = set()
    for m in CROSS_REF.finditer(outside_quotes):
        tail = m.group(2)
        if tail and not INTERNAL_MARK.search(tail):
            continue
        if NOT_LAW.match(outside_quotes, m.end()):
            continue
        sentence_start = re.split(r"[.;:]", outside_quotes[: m.start()])[-1]
        if AMEND_INSTRUCTION.match(sentence_start):
            continue
        found.update(int(n) for n in re.findall(r"\d+", m.group(1)))
    return sorted(found)


def build_amendment(
    store: dict[int, Amendment], footnotes: Mapping[int, str], number: int
) -> Amendment | None:
    """Return the amendment record for a footnote, creating it on first use."""
    if number not in footnotes:
        return None
    if number not in store:
        text = footnotes[number]
        law = AMENDING_LAW.search(text)
        dates = [f"{int(y):04d}-{int(m):02d}-{int(d):02d}" for d, m, y in EFFECTIVE.findall(text)]
        store[number] = Amendment(
            footnote_no=number,
            raw_text=text,
            amending_law=law.group(1) if law else None,
            effective_dates=dates,
        )
    return store[number]
