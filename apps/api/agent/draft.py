"""Check the model's text against the articles it was given, and word the warnings."""

from collections.abc import Sequence
from dataclasses import dataclass

from agent.citations import Citation, find_citations
from agent.prompts import REFUSAL_PREFIX, is_refusal
from retrieval.search import RetrievedArticle

UNCITED_FALLBACK = f"{REFUSAL_PREFIX}: không tạo được câu trả lời có trích dẫn hợp lệ."
# A streamed answer cannot be taken back, so what could not be checked is marked at its end.
UNCITED_NOTE = (
    "\n\nLưu ý: câu trả lời trên không dẫn được điều luật nào nằm trong phần đã tra cứu. "
    "Hãy đối chiếu với văn bản luật trước khi dựa vào."
)
UNGROUNDED_NOTE = (
    "\n\nLưu ý: {articles} được nhắc trong câu trả lời nhưng không nằm trong phần đã tra cứu, "
    "nên chưa được xác minh."
)


@dataclass(frozen=True)
class Draft:
    text: str
    citations: tuple[Citation, ...]
    ungrounded: tuple[int, ...]

    @property
    def acceptable(self) -> bool:
        return bool(self.citations) or is_refusal(self.text)


def draft_of(text: str, articles: Sequence[RetrievedArticle]) -> Draft:
    known = {article.article_no for article in articles}
    found = find_citations(text)
    return Draft(
        text=text,
        citations=tuple(c for c in found if c.article_no in known),
        ungrounded=tuple(c.article_no for c in found if c.article_no not in known),
    )


def closing_note(draft: Draft) -> str:
    notes = ""
    if draft.ungrounded:
        articles = ", ".join(f"Điều {number}" for number in sorted(set(draft.ungrounded)))
        notes += UNGROUNDED_NOTE.format(articles=articles)
    if not draft.acceptable:
        notes += UNCITED_NOTE
    return notes
