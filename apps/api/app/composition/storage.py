"""Where data is kept: vectors, files and the repositories (memory or Postgres)."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from qdrant_client import AsyncQdrantClient
from sqlalchemy import URL

from adapters.fakes.accounts import (
    InMemoryConsentRepository,
    InMemoryQuotaRepository,
    InMemoryUserRepository,
)
from adapters.fakes.activity import InMemoryFeedbackRepository, InMemoryRunLog
from adapters.fakes.conversations import InMemoryConversationRepository
from adapters.fakes.daily_cost import InMemoryDailyCostRepository
from adapters.fakes.documents import InMemoryDocumentRepository
from adapters.fakes.file_store import InMemoryFileStore
from adapters.fakes.vector_store import InMemoryVectorStore
from adapters.local_file_store import LocalFileStore
from adapters.postgres.accounts import (
    PostgresConsentRepository,
    PostgresQuotaRepository,
    PostgresUserRepository,
)
from adapters.postgres.activity import PostgresFeedbackRepository, PostgresRunLog
from adapters.postgres.conversations import PostgresConversationRepository
from adapters.postgres.daily_cost import PostgresDailyCostRepository
from adapters.postgres.documents import PostgresDocumentRepository
from adapters.postgres.engine import create_engine, create_sessions, database_url
from adapters.postgres.readiness import PostgresProbe
from adapters.qdrant_readiness import QdrantProbe
from adapters.qdrant_store import QdrantVectorStore
from adapters.s3_client import create_s3_client
from adapters.s3_file_store import S3FileStore
from app.config import Settings
from ports.consent_repository import ConsentRepository
from ports.conversation_repository import ConversationRepository
from ports.daily_cost import DailyCostRepository
from ports.document_repository import DocumentRepository
from ports.feedback_repository import FeedbackRepository
from ports.file_store import FileStore
from ports.quota_repository import QuotaRepository
from ports.readiness import ReadinessProbe
from ports.run_log import RunLog
from ports.user_repository import UserRepository
from ports.vector_store import VectorStore


@dataclass(frozen=True)
class Repositories:
    users: UserRepository
    consents: ConsentRepository
    quota: QuotaRepository
    run_log: RunLog
    feedback: FeedbackRepository
    documents: DocumentRepository
    conversations: ConversationRepository
    daily_cost: DailyCostRepository
    probes: tuple[ReadinessProbe, ...]
    close: Callable[[], Awaitable[None]]


async def _nothing_to_close() -> None:
    return None


def build_vector_store(settings: Settings) -> tuple[VectorStore, tuple[ReadinessProbe, ...]]:
    """The store, and what to ask to know that it is reachable (nothing for the memory one)."""
    if settings.vector_store == "memory":
        return InMemoryVectorStore(), ()
    client = AsyncQdrantClient(url=settings.qdrant_url)
    return QdrantVectorStore(client), (QdrantProbe(client),)


def build_file_store(settings: Settings) -> FileStore:
    if settings.file_store == "memory":
        return InMemoryFileStore()
    if settings.file_store == "s3":
        return build_s3_file_store(settings)
    return LocalFileStore(settings.file_store_dir)


def build_s3_file_store(settings: Settings) -> S3FileStore:
    secret = settings.s3_secret_access_key
    if secret is None:  # Settings refuses this; the check narrows the type for the client.
        raise ValueError("CLAUSECHECK_S3_SECRET_ACCESS_KEY is required")
    client = create_s3_client(
        settings.s3_endpoint_url,
        settings.s3_access_key_id,
        secret,
        settings.s3_region,
        settings.s3_timeout_s,
    )
    return S3FileStore(client, settings.s3_bucket, settings.s3_prefix)


def postgres_url(settings: Settings) -> URL:
    password = settings.postgres_password
    if password is None or not password.get_secret_value():
        raise ValueError("POSTGRES_PASSWORD is required")
    return database_url(
        settings.postgres_host,
        settings.postgres_port,
        settings.postgres_user,
        password.get_secret_value(),
        settings.postgres_db,
    )


def build_repositories(settings: Settings) -> Repositories:
    if settings.storage == "memory":
        return Repositories(
            users=InMemoryUserRepository(),
            consents=InMemoryConsentRepository(),
            quota=InMemoryQuotaRepository(),
            run_log=InMemoryRunLog(),
            feedback=InMemoryFeedbackRepository(),
            documents=InMemoryDocumentRepository(),
            conversations=InMemoryConversationRepository(),
            daily_cost=InMemoryDailyCostRepository(),
            probes=(),
            close=_nothing_to_close,
        )
    engine = create_engine(postgres_url(settings))
    sessions = create_sessions(engine)
    return Repositories(
        users=PostgresUserRepository(sessions),
        consents=PostgresConsentRepository(sessions),
        quota=PostgresQuotaRepository(sessions),
        run_log=PostgresRunLog(sessions),
        feedback=PostgresFeedbackRepository(sessions),
        documents=PostgresDocumentRepository(sessions),
        conversations=PostgresConversationRepository(sessions),
        daily_cost=PostgresDailyCostRepository(sessions),
        probes=(PostgresProbe(sessions),),
        close=engine.dispose,
    )
