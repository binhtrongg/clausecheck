"""The agent's read-only tools. They search with our own retriever and law catalog."""

import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Literal, Protocol

from pydantic import BaseModel, Field, PositiveInt, ValidationError

from events.step_labels import StepName, shorten_query
from ports.llm_client import ToolSpec
from retrieval.catalog import ChunkCatalog
from retrieval.search import RetrievedArticle, Retriever

logger = logging.getLogger(__name__)

ToolName = Literal[
    "search_law", "get_article", "read_articles", "calc_severance", "calc_overtime", "calc_leave"
]
READ_NAME: ToolName = "read_articles"
# Articles one read_articles call may ask for.
MAX_READ_IDS = 3


def step_name(name: ToolName) -> StepName:
    """The step a tool is reported as: all three calculators share `calc`."""
    match name:
        case "search_law":
            return "search"
        case "get_article":
            return "article"
        case "read_articles":
            return "read"
        case "calc_severance" | "calc_overtime" | "calc_leave":
            return "calc"


@dataclass(frozen=True)
class ToolContext:
    # Event block a nested tool (a future sub-agent) would hang its own steps under.
    parent_id: str | None = None
    # The user's own messages, this one first.
    user_texts: tuple[str, ...] = ()


@dataclass(frozen=True)
class ToolRequest:
    """Validated arguments, ready to run."""

    name: ToolName
    # What a step label says about the call: a shortened query, "Điều 25", a calculation's name.
    subject: str
    # What was asked for: the query, or the article number.
    argument: str
    follow_refs: bool = False
    # The articles a read_articles call asks for.
    article_ids: tuple[int, ...] = ()


@dataclass(frozen=True)
class ToolResult:
    articles: tuple[RetrievedArticle, ...]
    # Set by the calculators: the computed result, as text for the planner and the answer.
    calculation: str | None = None


class Tool(Protocol):
    spec: ToolSpec

    def parse(self, arguments: str) -> ToolRequest | None:
        """None when the model wrote arguments that do not fit the schema."""
        ...

    async def run(self, request: ToolRequest, ctx: ToolContext) -> ToolResult: ...


class _SearchArgs(BaseModel):
    query: str = Field(min_length=1, description="Truy vấn bằng ngôn ngữ pháp luật lao động")


class _ArticleArgs(BaseModel):
    article_no: int = Field(gt=0, description="Số của điều cần đọc")
    follow_refs: bool = Field(default=False, description="Kèm các điều mà điều này dẫn chiếu")


class _ReadArgs(BaseModel):
    article_ids: list[PositiveInt] = Field(
        min_length=1, max_length=MAX_READ_IDS, description="Số của các điều cần đọc"
    )


def read_request(article_ids: tuple[int, ...]) -> ToolRequest:
    named = ", ".join(f"Điều {number}" for number in article_ids)
    argument = ", ".join(str(number) for number in article_ids)
    return ToolRequest("read_articles", named, argument, article_ids=article_ids)


class SearchLawTool:
    spec = ToolSpec(
        name="search_law",
        description="Tìm trong Bộ luật Lao động các điều gần nghĩa nhất với truy vấn.",
        parameters=_SearchArgs.model_json_schema(),
    )

    def __init__(self, retriever: Retriever, *, top_k: int) -> None:
        self._retriever = retriever
        self._top_k = top_k

    def parse(self, arguments: str) -> ToolRequest | None:
        try:
            query = _SearchArgs.model_validate_json(arguments).query
        except ValidationError:
            return None
        return ToolRequest("search_law", shorten_query(query), query)

    async def run(self, request: ToolRequest, ctx: ToolContext) -> ToolResult:
        return ToolResult(tuple(await self._retriever.search(request.argument, self._top_k)))


class GetArticleTool:
    spec = ToolSpec(
        name="get_article",
        description="Đọc nguyên văn một điều của Bộ luật Lao động theo số điều.",
        parameters=_ArticleArgs.model_json_schema(),
    )

    def __init__(
        self,
        catalog: ChunkCatalog,
        refs: Mapping[int, Sequence[int]],
        *,
        law_id: str,
        max_refs: int,
    ) -> None:
        self._catalog = catalog
        self._refs = refs
        self._law_id = law_id
        self._max_refs = max_refs

    def parse(self, arguments: str) -> ToolRequest | None:
        try:
            args = _ArticleArgs.model_validate_json(arguments)
        except ValidationError:
            return None
        return ToolRequest(
            "get_article",
            f"Điều {args.article_no}",
            str(args.article_no),
            follow_refs=args.follow_refs,
        )

    async def run(self, request: ToolRequest, ctx: ToolContext) -> ToolResult:
        number = int(request.argument)
        numbers = [number]
        if request.follow_refs:
            cited = [no for no in self._refs.get(number, ()) if no != number]
            if len(cited) > self._max_refs:
                logger.info("get_article: %d references left out", len(cited) - self._max_refs)
            numbers += cited[: self._max_refs]
        found = (self.article(no) for no in numbers)
        return ToolResult(tuple(article for article in found if article))

    def article(self, number: int) -> RetrievedArticle | None:
        chunks = tuple(
            c for c in self._catalog.chunks if c.law_id == self._law_id and c.article_no == number
        )
        return RetrievedArticle(article_no=number, score=1.0, chunks=chunks) if chunks else None


class ReadArticlesTool:
    """Whole articles from the law's own text, without retrieval."""

    spec = ToolSpec(
        name=READ_NAME,
        description="Đọc toàn văn các điều đã thấy trong kết quả tìm hoặc dòng Dẫn tới.",
        parameters=_ReadArgs.model_json_schema(),
    )

    def __init__(self, fetch: Callable[[int], RetrievedArticle | None]) -> None:
        self._fetch = fetch

    def parse(self, arguments: str) -> ToolRequest | None:
        try:
            ids = _ReadArgs.model_validate_json(arguments).article_ids
        except ValidationError:
            return None
        return read_request(tuple(dict.fromkeys(ids)))

    def exists(self, number: int) -> bool:
        return self._fetch(number) is not None

    async def run(self, request: ToolRequest, ctx: ToolContext) -> ToolResult:
        found = (self._fetch(number) for number in request.article_ids)
        return ToolResult(tuple(article for article in found if article))
