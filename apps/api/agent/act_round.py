"""Runs the tool calls of one planning round, one handler for each kind of call."""

import asyncio
import logging
import sys
from collections.abc import Mapping
from dataclasses import dataclass, field

from langgraph.config import get_stream_writer

from agent.article_links import ArticleLinks
from agent.calc.tools import CalcTool
from agent.planner_prompt import BAD_CALL, NO_CALLS_LEFT, UNKNOWN_IDS, tool_result_text
from agent.progress import Expanded, ToolFinished, ToolStarted
from agent.tool_read import ToolRead, render_reads
from agent.tools import (
    READ_NAME,
    ReadArticlesTool,
    Tool,
    ToolContext,
    ToolRequest,
    ToolResult,
    read_request,
)
from agent.xref import CrossReferences
from ports.llm_client import ChatMessage, ToolCall
from retrieval.search import RetrievedArticle

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ActSettings:
    tools: Mapping[str, Tool]
    max_search_calls: int
    max_calc_calls: int
    max_read_calls: int
    preview_chars: int
    xref: CrossReferences | None
    links: ArticleLinks | None
    # Leave out of a result what an earlier one already sent.
    dedupe: bool = False
    # Start the searches of one round together instead of one after another.
    parallel: bool = False

    def is_calc(self, call: ToolCall) -> bool:
        return isinstance(self.tools.get(call.name), CalcTool)

    def is_read(self, call: ToolCall) -> bool:
        return call.name == READ_NAME and call.name in self.tools


def parse_call(tools: Mapping[str, Tool], call: ToolCall) -> tuple[Tool, ToolRequest] | None:
    tool = tools.get(call.name)
    request = tool.parse(call.arguments) if tool else None
    if tool is None or request is None:
        logger.warning("invalid tool call to %r", call.name[:40])
        return None
    return tool, request


async def run_tool(
    tool: Tool,
    request: ToolRequest,
    context: ToolContext,
    started: asyncio.Task[ToolResult] | None = None,
) -> ToolResult:
    """`started` is the same call, already running; the steps are still reported in order."""
    write = get_stream_writer()
    write(ToolStarted(request))
    result = await (tool.run(request, context) if started is None else started)
    write(ToolFinished(request, result.articles, result.calculation))
    return result


def _log_refused(tool: Tool, refused: list[int]) -> None:
    """Numbers only: what the model asked for is not content."""
    exists = tool.exists if isinstance(tool, ReadArticlesTool) else lambda _: True
    logger.warning(
        "read_articles: refused unknown=%s not_in_earlier_results=%s",
        [no for no in refused if not exists(no)],
        [no for no in refused if exists(no)],
    )


@dataclass
class ActRound:
    settings: ActSettings
    messages: list[ChatMessage]
    searches: int
    calcs: int
    article_reads: int
    # Articles that searches and reads returned, those fetched as their references, and those
    # named to the planner as references it may read.
    searched: tuple[int, ...]
    expanded: tuple[int, ...]
    linked: tuple[int, ...]
    reads: tuple[ToolRead, ...]
    found: tuple[RetrievedArticle, ...]
    context: ToolContext
    # False while every call was refused.
    progressed: bool = False
    # Searches started ahead of their turn, by call id.
    _started: dict[str, asyncio.Task[ToolResult]] = field(default_factory=dict)

    async def run(self, calls: tuple[ToolCall, ...]) -> None:
        """Run the calls of one round; their results are taken in the order they were asked."""
        if self.settings.parallel:
            self._start_searches(calls)
        try:
            for call in calls:
                await self.handle(call)
        finally:
            await self._cancel_started()

    def _start_searches(self, calls: tuple[ToolCall, ...]) -> None:
        """Only searches wait on a provider; the other tools read what is in memory."""
        used = self.searches
        for call in calls:
            if self.settings.is_calc(call) or self.settings.is_read(call):
                continue
            if used >= self.settings.max_search_calls:
                return
            used += 1
            tool = self.settings.tools.get(call.name)
            request = tool.parse(call.arguments) if tool else None
            if tool is not None and request is not None:
                self._started[call.id] = asyncio.create_task(tool.run(request, self.context))

    async def _cancel_started(self) -> None:
        for task in self._started.values():
            task.cancel()
        # Collected so that a failure of one that was never awaited is not reported twice.
        await asyncio.gather(*self._started.values(), return_exceptions=True)
        self._started.clear()

    async def handle(self, call: ToolCall) -> None:
        if self.settings.is_calc(call):
            content = await self._calculate(call)
        elif self.settings.is_read(call):
            content = await self._read(call)
        else:
            content = await self._search(call)
        self.messages.append(ChatMessage(role="tool", content=content, tool_call_id=call.id))

    def _admit(self, used: int, limit: int) -> bool:
        if used >= limit:
            logger.info("tool call dropped: limit of %d reached", limit)
            return False
        self.progressed = True
        return True

    async def _calculate(self, call: ToolCall) -> str:
        if not self._admit(self.calcs, self.settings.max_calc_calls):
            return NO_CALLS_LEFT
        self.calcs += 1
        parsed = parse_call(self.settings.tools, call)
        if parsed is None:
            return BAD_CALL
        result = await run_tool(*parsed, self.context)
        if result.calculation is not None:
            return result.calculation
        return tool_result_text(result.articles, self.settings.preview_chars)

    async def _search(self, call: ToolCall) -> str:
        """search_law and get_article: they share the search budget."""
        if not self._admit(self.searches, self.settings.max_search_calls):
            return NO_CALLS_LEFT
        self.searches += 1
        parsed = parse_call(self.settings.tools, call)
        if parsed is None:
            return BAD_CALL
        started = self._started.pop(call.id, None)
        found = (await run_tool(*parsed, self.context, started)).articles
        if parsed[1].name == "get_article" and not found:
            logger.warning("get_article: refused unknown=[%s]", int(parsed[1].argument))
        text = tool_result_text(found, self.settings.preview_chars)
        if not found:
            return text
        self.searched += tuple(a.article_no for a in found)
        extra = self._expand()
        self.found += (*found, *extra)
        notes = self._link(parsed[1], found)
        untracked = self.settings.xref is None and self.settings.links is None
        if untracked and not self.settings.dedupe:
            return text
        return self._keep(ToolRead(call.id, found, extra, self.settings.preview_chars, notes=notes))

    def _keep(self, read: ToolRead) -> str:
        """Remember a result, and return what the planner is sent of it."""
        self.reads += (read,)
        return render_reads(self.reads, self.settings.dedupe)[-1]

    async def _read(self, call: ToolCall) -> str:
        """Whole articles by number, only ones this question has already come across."""
        if not self._admit(self.article_reads, self.settings.max_read_calls):
            return NO_CALLS_LEFT
        self.article_reads += 1
        parsed = parse_call(self.settings.tools, call)
        if parsed is None:
            return BAD_CALL
        tool, request = parsed
        allowed = {*self.searched, *self.linked}
        wanted = tuple(no for no in request.article_ids if no in allowed)
        refused = [no for no in request.article_ids if no not in allowed]
        footer = ""
        if refused:
            _log_refused(tool, refused)
            footer = UNKNOWN_IDS.format(articles=", ".join(f"Điều {no}" for no in refused))
        if not wanted:
            return footer
        found = (await run_tool(tool, read_request(wanted), self.context)).articles
        self.searched += tuple(a.article_no for a in found)
        self.found += found
        # No preview limit: the planner asked for the whole text.
        return self._keep(ToolRead(call.id, found, (), sys.maxsize, footer=footer, whole=True))

    def _expand(self) -> tuple[RetrievedArticle, ...]:
        if self.settings.xref is None:
            return ()
        extra = self.settings.xref.expand(self.searched, {*self.searched, *self.expanded})
        if extra:
            get_stream_writer()(Expanded(extra))
            self.expanded += tuple(a.article_no for a in extra)
        return extra

    def _link(self, request: ToolRequest, found: tuple[RetrievedArticle, ...]) -> Mapping[int, str]:
        if self.settings.links is None or request.name != "search_law":
            return {}
        notes, named = self.settings.links.notes(found, set(self.searched))
        self.linked = tuple(dict.fromkeys((*self.linked, *named)))
        return notes
