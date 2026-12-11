"""Put an article the query names ("khoản 2 Điều 35") at the head of what was retrieved.

A number in "Điều 5 của hợp đồng" is not an article of the law, so a number followed or led by
another document is left alone. Missing a mention costs nothing (retrieval still runs), so the
patterns lean towards leaving a doubtful one out.
"""

import logging
import re
import unicodedata
from dataclasses import dataclass

from retrieval.catalog import ChunkCatalog, LawChunk
from retrieval.search import RetrievedArticle, Retriever

logger = logging.getLogger(__name__)

# A query that lists more than this is not asking to read each of them.
MAX_NAMED = 3

_MENTION = re.compile(
    r"(?:\bkhoản\s+(?P<before>\d+)\s*,?\s*(?:của\s+)?)?"
    r"\bđiều\s+(?P<article>\d+)(?!\w|\.\d)"
    r"(?:\s*,?\s*khoản\s+(?P<after>\d+)(?!\w)(?!\s*(?:của\s+)?điều))?"
)
_OWN_LAW = re.compile(
    r"\s*,?\s*(?:(?:của|trong|tại)\s+)?(?:bllđ|(?:bộ\s+)?luật\s+lao\s+động)"
    r"(?!\s+(?:năm\s+)?(?:19\d\d|200\d|201[0-8]))"
)
_DOCUMENT = (
    r"(?:hợp\s+đồng|hđ(?:lđ|tv)?|nội\s+quy|quy\s+chế|thỏa\s+ước|thoả\s+ước|phụ\s+lục"
    r"|thỏa\s+thuận|thoả\s+thuận|cam\s+kết)"
)
_OTHER_AFTER = re.compile(
    r"\s*,?\s*(?:(?:của|trong|tại|ở)\s+)?(?:(?:cái|bản|file)\s+)?"
    rf"(?:{_DOCUMENT}|quyết\s+định|nghị\s+định|thông\s+tư|luật|bộ\s+luật(?!\s+này)"
    r"|điều\s+lệ|biên\s+bản|văn\s+bản|đơn|công\s+ty|quy\s+định\s+(?:công\s+ty|nội\s+bộ))(?!\w)"
)
# "Trong hợp đồng của em, điều 5", "hợp đồng ghi ở điều 5": the document comes first.
_OTHER_BEFORE = re.compile(
    rf"(?:(?:trong|tại|ở)\s+(?:(?:cái|bản|file)\s+)?{_DOCUMENT}(?:(?!theo|luật)[^.?!;]){{0,30}}"
    rf"|{_DOCUMENT}(?:\s+(?:của\s+)?(?:em|tôi|mình|anh|chị))?\s+(?:có|ghi)(?:\s+(?:ở|tại|trong))?\s*)$"
)


@dataclass(frozen=True)
class Mention:
    article_no: int
    clause_no: str | None


def _belongs_elsewhere(before: str, after: str) -> bool:
    """Whether the number is an article of another document. Naming the labour code wins."""
    if _OWN_LAW.match(after):
        return False
    return bool(_OTHER_AFTER.match(after) or _OTHER_BEFORE.search(before))


def named_articles(query: str) -> list[Mention]:
    """The articles of the labour code the query names, in the order named, each once."""
    text = unicodedata.normalize("NFC", query).lower()
    found: dict[int, Mention] = {}
    for match in _MENTION.finditer(text):
        if _belongs_elsewhere(text[: match.start()], text[match.end() :]):
            continue
        number = int(match["article"])
        found.setdefault(number, Mention(number, match["before"] or match["after"]))
    return list(found.values())


class ExplicitArticleRetriever:
    """Adds the named articles in front; what the inner retriever found all stays."""

    def __init__(self, inner: Retriever, catalog: ChunkCatalog) -> None:
        self._inner = inner
        self.law_id = inner.law_id
        self._chunks: dict[int, list[LawChunk]] = {}
        for chunk in catalog.chunks:
            if chunk.law_id == inner.law_id:
                self._chunks.setdefault(chunk.article_no, []).append(chunk)

    async def search(self, question: str, top_k: int) -> list[RetrievedArticle]:
        found = await self._inner.search(question, top_k)
        known = [m for m in named_articles(question) if m.article_no in self._chunks]
        if len(known) > MAX_NAMED:
            logger.info("%d named articles over the cap were not added", len(known) - MAX_NAMED)
        by_number = {article.article_no: article for article in found}
        front = [self._article(m, by_number.get(m.article_no)) for m in known[:MAX_NAMED]]
        named = {article.article_no for article in front}
        return front + [article for article in found if article.article_no not in named]

    def _article(self, mention: Mention, found: RetrievedArticle | None) -> RetrievedArticle:
        """The named clause first when the article is split by clause; all of it if unfound."""
        whole = self._chunks[mention.article_no]
        clause = [c for c in whole if c.clause_no == mention.clause_no and c.clause_no]
        chunks = [*clause, *(found.chunks if found else () if clause else whole)]
        unique = tuple({c.chunk_id: c for c in chunks}.values())
        return RetrievedArticle(mention.article_no, found.score if found else 1.0, unique)
