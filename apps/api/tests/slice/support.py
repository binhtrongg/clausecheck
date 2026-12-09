"""A pipeline over a two-article corpus with fake adapters."""

from collections.abc import AsyncGenerator

from fastapi import Request, Response

from adapters.fakes.accounts import InMemoryQuotaRepository
from adapters.fakes.embedder import FakeEmbedder
from adapters.fakes.llm import ScriptedLLM
from adapters.fakes.vector_store import InMemoryVectorStore
from adapters.system_clock import SystemClock
from agent.answer import AnswerPipeline
from app.auth.subject import Subject
from app.chat.service import ChatService
from app.chat.state import Caller
from app.composition import Container, chat_service, conversation_service
from app.config import Settings
from app.conversation.service import ConversationService
from app.quota.policy import QuotaLimits
from app.quota.service import QuotaService
from events.schema import Event
from ingestion.index.law_index import index_law
from ports.vector_store import VectorStore
from retrieval.catalog import ChunkCatalog, LawChunk
from retrieval.search import DenseRetriever

LAW_ID = "test-law"


def chunk(article_no: int, clause_no: str | None, text: str) -> LawChunk:
    suffix = f":{clause_no}" if clause_no else ""
    return LawChunk(
        chunk_id=f"{LAW_ID}:{article_no}{suffix}",
        law_id=LAW_ID,
        article_no=article_no,
        clause_no=clause_no,
        article_title=f"Tiêu đề {article_no}",
        text=text,
    )


CATALOG = ChunkCatalog([chunk(1, "1", "một-một"), chunk(1, "2", "một-hai"), chunk(2, None, "hai")])


async def build_pipeline(
    replies: list[str], *, store: VectorStore | None = None, collection: str = "laws"
) -> AnswerPipeline:
    embedder = FakeEmbedder()
    store = store or InMemoryVectorStore()
    await index_law(CATALOG, embedder, store, collection=collection, law_id=LAW_ID)
    retriever = DenseRetriever(embedder, store, CATALOG, collection=collection, law_id=LAW_ID)
    return AnswerPipeline(retriever, ScriptedLLM(replies), top_k=2)


RUN_MAX_SECONDS = 30.0
GUEST = Subject("g_test", "guest")
CALLER = Caller(GUEST, "203.0.113.7")


def quota_service(daily_questions: int = 1000, ip_questions: int | None = None) -> QuotaService:
    limits = QuotaLimits(
        daily_questions, ip_questions or daily_questions, daily_questions, daily_questions
    )
    return QuotaService(InMemoryQuotaRepository(), SystemClock(), limits, b"test-key")


def conversations_for(container: Container) -> ConversationService:
    return conversation_service(container, Settings())


def chat_for(container: Container, quota: QuotaService | None = None) -> ChatService:
    return chat_service(
        container, quota or quota_service(), conversations_for(container), RUN_MAX_SECONDS
    )


async def open_stream(
    service: ChatService,
    question: str = "hỏi",
    caller: Caller = CALLER,
    conversation_id: str | None = None,
) -> AsyncGenerator[Event]:
    return service.stream(await service.open(question, caller, conversation_id))


async def ask(
    service: ChatService,
    question: str = "hỏi",
    caller: Caller = CALLER,
    conversation_id: str | None = None,
) -> list[Event]:
    stream = await open_stream(service, question, caller, conversation_id)
    return [event async for event in stream]


async def fixed_subject(request: Request, response: Response) -> Subject:
    return GUEST
