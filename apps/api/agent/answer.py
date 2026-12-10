"""Retrieve, then answer with citations, reporting each step as events."""

import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace

from agent.agentic import SearchOutcome, SearchStrategy
from agent.amendments import AmendmentNotice, PendingAmendments
from agent.answer_stream import stream_text
from agent.citations import Citation, find_citations
from agent.context import RunContext, SearchContext, attachment_meta
from agent.no_search import safe_reply
from agent.prompts import (
    CITATION_REMINDER,
    REFUSAL_PREFIX,
    SYSTEM_PROMPT,
    is_refusal,
    user_prompt,
)
from agent.rewrite import QueryRewriter
from events.emitter import RunEmitter
from events.schema import CitationBlock, TextBlock, TextDelta, Usage
from ports.llm_client import ChatMessage, LLMClient, StreamingLLMClient
from retrieval.search import RetrievedArticle, Retriever, article_numbers

logger = logging.getLogger(__name__)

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
class Answer:
    text: str
    citations: tuple[Citation, ...]
    retrieved: tuple[RetrievedArticle, ...]
    usage: Usage
    llm_calls: int
    # Articles the model cited although they were not in the context.
    ungrounded: tuple[int, ...] = ()
    # Set when the model's text was replaced because it never cited a retrieved article.
    rejected_text: str | None = None
    # What agentic search did; `usage` and `llm_calls` include its planner calls.
    search: SearchOutcome | None = None
    # Ids of the pending amendments whose notices were put in the prompt.
    amendment_ids: tuple[str, ...] = ()
    # The text went to the user while it was written, so it could not be replaced; `text` is
    # the model's own text, and the user also saw a note if it was not fully verified.
    streamed: bool = False


@dataclass(frozen=True)
class _Draft:
    text: str
    citations: tuple[Citation, ...]
    ungrounded: tuple[int, ...]

    @property
    def acceptable(self) -> bool:
        return bool(self.citations) or is_refusal(self.text)


def _draft(text: str, articles: Sequence[RetrievedArticle]) -> _Draft:
    known = {article.article_no for article in articles}
    found = find_citations(text)
    return _Draft(
        text=text,
        citations=tuple(c for c in found if c.article_no in known),
        ungrounded=tuple(c.article_no for c in found if c.article_no not in known),
    )


@dataclass(frozen=True)
class _Turn:
    """What one answer is written from."""

    question: str
    history: Sequence[ChatMessage]
    calculations: Sequence[str]
    context: RunContext


class AnswerPipeline:
    def __init__(
        self,
        retriever: Retriever,
        llm: LLMClient,
        *,
        top_k: int,
        rewriter: QueryRewriter | None = None,
        agent: SearchStrategy | None = None,
        amendments: PendingAmendments | None = None,
        stream: bool = False,
        system_prompt: str = SYSTEM_PROMPT,
    ) -> None:
        if stream and not isinstance(llm, StreamingLLMClient):
            raise ValueError("streaming needs an LLM client that can stream")
        self.retriever = retriever
        self.rewriter = rewriter
        self.agent = agent
        self.amendments = amendments
        self._llm = llm
        self.top_k = top_k
        self._stream = stream
        self.system_prompt = system_prompt

    async def run(
        self,
        question: str,
        emitter: RunEmitter,
        history: Sequence[ChatMessage] = (),
        context: RunContext | None = None,
    ) -> Answer:
        context = context or RunContext()
        await emitter.run_start()
        turn = _Turn(question, history, (), context)
        if self.agent is None:
            # Only retrieval sees the rewritten query; the answer is about the user's own words.
            query = await self._rewrite(question, emitter)
            articles = await self._retrieve(query, emitter)
            answer = await self._generate(turn, articles, emitter)
        else:
            answer = await self._answer_with(self.agent, turn, emitter)
        await self._publish(answer, emitter, context.restore)
        await emitter.run_stop(answer.usage)
        return answer

    async def _answer_with(self, agent: SearchStrategy, turn: _Turn, emitter: RunEmitter) -> Answer:
        # The planner gets metadata about the files, never their text.
        context = turn.context
        found = await agent.search(
            turn.question,
            emitter,
            SearchContext(
                turn.history,
                attachment_meta(context.attachments),
                context.flags,
                context.recall,
            ),
        )
        if found.reply is not None:
            answer = await self._reply_without_search(found.reply, context)
        else:
            answer = await self._generate(
                replace(turn, calculations=found.calculations), list(found.articles), emitter
            )
        usage = Usage(
            input_tokens=answer.usage.input_tokens + found.input_tokens,
            output_tokens=answer.usage.output_tokens + found.output_tokens,
        )
        return replace(
            answer, usage=usage, llm_calls=answer.llm_calls + found.planner_calls, search=found
        )

    async def _reply_without_search(self, reply: str, context: RunContext) -> Answer:
        """No article was read, so a reply that names law is not shown."""
        text = safe_reply(reply)
        if context.on_no_search is not None:
            await context.on_no_search()
        usage = Usage(input_tokens=0, output_tokens=0)
        return Answer(text, (), (), usage, llm_calls=0)

    async def _rewrite(self, question: str, emitter: RunEmitter) -> str:
        if self.rewriter is None:
            return question
        async with emitter.step("rewrite"):
            rewrite = await self.rewriter.rewrite(question)
        return self.rewriter.search_query(rewrite)

    async def _retrieve(self, question: str, emitter: RunEmitter) -> list[RetrievedArticle]:
        async with emitter.step("search_direct") as block_id:
            articles = await self.retriever.search(question, self.top_k)
            await emitter.end_step(block_id, articles=article_numbers(articles))
        return articles

    def _messages(self, turn: _Turn, articles: list[RetrievedArticle]) -> list[ChatMessage]:
        # Earlier turns only give context to the wording; the laws come from this turn's search.
        notices = self._notices(articles)
        prompt = user_prompt(
            turn.question, articles, notices, turn.calculations, turn.context.attachments
        )
        return [
            ChatMessage(role="system", content=self.system_prompt),
            *turn.history,
            ChatMessage(role="user", content=prompt),
        ]

    async def _generate(
        self, turn: _Turn, articles: list[RetrievedArticle], emitter: RunEmitter
    ) -> Answer:
        messages = self._messages(turn, articles)
        amendment_ids = tuple(n.amendment_id for n in self._notices(articles))
        if isinstance(self._llm, StreamingLLMClient) and self._stream:
            return await self._generate_streamed(
                self._llm, messages, articles, emitter, turn.context.restore, amendment_ids
            )
        response = await self._llm.complete(messages)
        draft = _draft(response.text, articles)
        usage = Usage(input_tokens=response.input_tokens, output_tokens=response.output_tokens)
        calls = 1
        if not draft.acceptable:
            logger.warning("answer had no valid citation, asking once more")
            messages += [
                ChatMessage(role="assistant", content=response.text),
                ChatMessage(role="user", content=CITATION_REMINDER),
            ]
            response = await self._llm.complete(messages)
            draft = _draft(response.text, articles)
            usage.input_tokens += response.input_tokens
            usage.output_tokens += response.output_tokens
            calls += 1
        return Answer(
            text=draft.text if draft.acceptable else UNCITED_FALLBACK,
            citations=draft.citations,
            retrieved=tuple(articles),
            usage=usage,
            llm_calls=calls,
            ungrounded=draft.ungrounded,
            rejected_text=None if draft.acceptable else draft.text,
            amendment_ids=amendment_ids,
        )

    async def _generate_streamed(
        self,
        llm: StreamingLLMClient,
        messages: list[ChatMessage],
        articles: list[RetrievedArticle],
        emitter: RunEmitter,
        restore: Callable[[str], str] | None,
        amendment_ids: tuple[str, ...],
    ) -> Answer:
        """No second attempt: text already shown cannot be taken back, so it is marked."""

        def note(text: str) -> str:
            return _closing_note(_draft(text, articles))

        streamed = await stream_text(llm, messages, emitter, restore, note)
        draft = _draft(streamed.text, articles)
        if not draft.acceptable:
            logger.warning("streamed answer had no valid citation, shown with a note")
        return Answer(
            text=draft.text,
            citations=draft.citations,
            retrieved=tuple(articles),
            usage=Usage(input_tokens=streamed.input_tokens, output_tokens=streamed.output_tokens),
            llm_calls=1,
            ungrounded=draft.ungrounded,
            amendment_ids=amendment_ids,
            streamed=True,
        )

    def _notices(self, articles: Sequence[RetrievedArticle]) -> tuple[AmendmentNotice, ...]:
        if self.amendments is None:
            return ()
        return self.amendments.notices_for(article.article_no for article in articles)

    async def _publish(
        self, answer: Answer, emitter: RunEmitter, restore: Callable[[str], str] | None
    ) -> None:
        if not answer.streamed:
            # The text is checked for citations first, so it is sent as one delta.
            # Placeholders go back to the user's own values only on the way out to the user.
            text = answer.text if restore is None else restore(answer.text)
            async with emitter.block(TextBlock()) as block_id:
                await emitter.delta(block_id, TextDelta(text=text))
        # Only citations that were in the retrieved context get a block.
        for citation in answer.citations:
            block = CitationBlock(
                law_id=self.retriever.law_id,
                article_no=citation.article_no,
                clause_no=citation.clause_no,
            )
            async with emitter.block(block):
                pass


def _closing_note(draft: _Draft) -> str:
    notes = ""
    if draft.ungrounded:
        articles = ", ".join(f"Điều {number}" for number in sorted(set(draft.ungrounded)))
        notes += UNGROUNDED_NOTE.format(articles=articles)
    if not draft.acceptable:
        notes += UNCITED_NOTE
    return notes
