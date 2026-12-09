"""Retrieve, then answer with citations, reporting each step as events."""

import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace

from agent.agentic import SearchOutcome, SearchStrategy
from agent.amendments import AmendmentNotice, PendingAmendments
from agent.attachments import AttachmentText
from agent.citations import Citation, find_citations
from agent.context import RunContext, SearchContext, attachment_meta
from agent.prompts import CITATION_REMINDER, REFUSAL_PREFIX, SYSTEM_PROMPT, user_prompt
from agent.rewrite import QueryRewriter
from events.emitter import RunEmitter
from events.schema import CitationBlock, StatusDelta, StepBlock, TextBlock, TextDelta, Usage
from ports.llm_client import ChatMessage, LLMClient
from retrieval.search import RetrievedArticle, Retriever

logger = logging.getLogger(__name__)

UNCITED_FALLBACK = f"{REFUSAL_PREFIX}: không tạo được câu trả lời có trích dẫn hợp lệ."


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


@dataclass(frozen=True)
class _Draft:
    text: str
    citations: tuple[Citation, ...]
    ungrounded: tuple[int, ...]

    @property
    def acceptable(self) -> bool:
        return bool(self.citations) or self.text.lstrip().startswith(REFUSAL_PREFIX)


def _draft(text: str, articles: Sequence[RetrievedArticle]) -> _Draft:
    known = {article.article_no for article in articles}
    found = find_citations(text)
    return _Draft(
        text=text,
        citations=tuple(c for c in found if c.article_no in known),
        ungrounded=tuple(c.article_no for c in found if c.article_no not in known),
    )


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
    ) -> None:
        self.retriever = retriever
        self.rewriter = rewriter
        self.agent = agent
        self.amendments = amendments
        self._llm = llm
        self.top_k = top_k

    async def run(
        self,
        question: str,
        emitter: RunEmitter,
        history: Sequence[ChatMessage] = (),
        context: RunContext | None = None,
    ) -> Answer:
        context = context or RunContext()
        await emitter.run_start()
        if self.agent is None:
            # Only retrieval sees the rewritten query; the answer is about the user's own words.
            query = await self._rewrite(question, emitter)
            articles = await self._retrieve(query, emitter)
            answer = await self._generate(question, articles, history, (), context.attachments)
        else:
            answer = await self._answer_with(self.agent, question, emitter, history, context)
        await self._publish(answer, emitter, context.restore)
        await emitter.run_stop(answer.usage)
        return answer

    async def _answer_with(
        self,
        agent: SearchStrategy,
        question: str,
        emitter: RunEmitter,
        history: Sequence[ChatMessage],
        context: RunContext,
    ) -> Answer:
        # The planner gets metadata about the files, never their text.
        found = await agent.search(
            question,
            emitter,
            SearchContext(history, attachment_meta(context.attachments), context.flags),
        )
        answer = await self._generate(
            question, list(found.articles), history, found.calculations, context.attachments
        )
        usage = Usage(
            input_tokens=answer.usage.input_tokens + found.input_tokens,
            output_tokens=answer.usage.output_tokens + found.output_tokens,
        )
        return replace(
            answer, usage=usage, llm_calls=answer.llm_calls + found.planner_calls, search=found
        )

    async def _rewrite(self, question: str, emitter: RunEmitter) -> str:
        if self.rewriter is None:
            return question
        step = StepBlock(kind="rewrite_query", label="Đang diễn đạt lại câu hỏi")
        async with emitter.block(step):
            rewrite = await self.rewriter.rewrite(question)
        return self.rewriter.search_query(rewrite)

    async def _retrieve(self, question: str, emitter: RunEmitter) -> list[RetrievedArticle]:
        step = StepBlock(kind="search_law", label="Đang tìm điều luật liên quan")
        async with emitter.block(step) as block_id:
            articles = await self.retriever.search(question, self.top_k)
            await emitter.delta(block_id, StatusDelta(text=f"tìm được {len(articles)} điều"))
        return articles

    async def _generate(
        self,
        question: str,
        articles: list[RetrievedArticle],
        history: Sequence[ChatMessage],
        calculations: Sequence[str] = (),
        attachments: Sequence[AttachmentText] = (),
    ) -> Answer:
        # Earlier turns only give context to the wording; the laws come from this turn's search.
        notices = self._notices(articles)
        prompt = user_prompt(question, articles, notices, calculations, attachments)
        messages = [
            ChatMessage(role="system", content=SYSTEM_PROMPT),
            *history,
            ChatMessage(role="user", content=prompt),
        ]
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
            amendment_ids=tuple(notice.amendment_id for notice in notices),
        )

    def _notices(self, articles: Sequence[RetrievedArticle]) -> tuple[AmendmentNotice, ...]:
        if self.amendments is None:
            return ()
        return self.amendments.notices_for(article.article_no for article in articles)

    async def _publish(
        self, answer: Answer, emitter: RunEmitter, restore: Callable[[str], str] | None
    ) -> None:
        # The text is checked for citations first, so it is sent as one delta, not token by token.
        # Placeholders go back to the user's own values only on the way out to the user.
        text = answer.text if restore is None else restore(answer.text)
        async with emitter.block(TextBlock()) as block_id:
            await emitter.delta(block_id, TextDelta(text=text))
        for citation in answer.citations:
            block = CitationBlock(
                law_id=self.retriever.law_id,
                article_no=citation.article_no,
                clause_no=citation.clause_no,
            )
            async with emitter.block(block):
                pass
