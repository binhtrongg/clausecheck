"""What is sent in the round kept for the calculators, once the planner can no longer search.

It is a request of its own, not the planner's history sent again: the question, then the articles
found, by title and by the start of the clauses the search matched.
"""

from collections.abc import Sequence

from ports.llm_client import ChatMessage, ToolSpec
from retrieval.catalog import LawChunk
from retrieval.search import RetrievedArticle

CALC_ROUND_PROMPT = """\
Bước tra cứu đã xong, không tìm thêm được nữa. Việc còn lại: quyết định có gọi công cụ calc_*
không. Nếu người dùng đã nêu số liệu và hỏi số tiền hoặc số ngày thì gọi đúng công cụ với đúng
số liệu đã nêu, đừng tự tính. Thiếu số liệu hoặc không cần tính thì không gọi, chỉ viết "xong"."""

# The whole request: prompt, question, tool schemas and articles.
CALC_ROUND_MAX_TOKENS = 6000
CLAUSE_CHARS = 400
_HEADER = "Các điều đã tìm:"


def _clause_start(chunk: LawChunk) -> str:
    """The chunk without the chapter, title and lead-in that it repeats."""
    lines = chunk.text.split("\n")
    marker = f"{chunk.clause_no}. " if chunk.clause_no else f"Điều {chunk.article_no}."
    for index, line in enumerate(lines):
        if line.startswith(marker):
            kept = lines[index:] if chunk.clause_no else lines[index + 1 :]
            return "\n".join(kept)[:CLAUSE_CHARS]
    return chunk.text[:CLAUSE_CHARS]


def _articles_text(articles: Sequence[RetrievedArticle], max_chars: int) -> str:
    """Every title first, then clauses in the order the articles were found, while they fit."""
    unique = {a.article_no: a for a in reversed(articles)}
    ordered = [unique[no] for no in dict.fromkeys(a.article_no for a in articles)]
    blocks = [[f"Điều {a.article_no}. {a.chunks[0].article_title}"] for a in ordered]
    size = len(_HEADER) + sum(len(block[0]) + 1 for block in blocks)
    for block, article in zip(blocks, ordered, strict=True):
        for chunk in article.chunks:
            clause = _clause_start(chunk)
            if size + len(clause) + 1 > max_chars:
                break
            block.append(clause)
            size += len(clause) + 1
    # Cut as a last resort: titles alone can pass the limit.
    return "\n".join((_HEADER, *(line for block in blocks for line in block)))[:max_chars]


def calc_round_messages(
    question: str,
    articles: Sequence[RetrievedArticle],
    tools: Sequence[ToolSpec],
    chars_per_token: float,
) -> list[ChatMessage]:
    """`question` is the planner's input, so it carries what a follow-up refers to."""
    schemas = sum(len(t.name) + len(t.description) + len(str(t.parameters)) for t in tools)
    room = int(CALC_ROUND_MAX_TOKENS * chars_per_token)
    room -= len(CALC_ROUND_PROMPT) + len(question) + schemas
    content = question
    if articles:
        content = f"{question}\n\n{_articles_text(articles, max(room - 2, 0))}"
    return [
        ChatMessage(role="system", content=CALC_ROUND_PROMPT),
        ChatMessage(role="user", content=content),
    ]
