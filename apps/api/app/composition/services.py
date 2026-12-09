"""Application services, built from the container's ports."""

from datetime import timedelta

from app.chat.screening import Screener
from app.chat.service import ChatDependencies, ChatService
from app.composition.container import Container
from app.config import Settings
from app.conversation.policy import ConversationPolicy, HistoryPolicy, Retention
from app.conversation.service import ConversationService
from app.feedback.service import FeedbackService
from app.quota.service import QuotaService
from app.upload.ingest import CostBooking, Ingestor, IngestSettings
from app.upload.service import UploadService
from ingestion.attachments.inspect import UploadLimits
from ingestion.attachments.reader import AttachmentReader, ReaderSettings


def conversation_service(container: Container, settings: Settings) -> ConversationService:
    retention = Retention(
        guest=timedelta(days=settings.guest_conversation_days),
        user=timedelta(days=settings.user_conversation_days),
    )
    history = HistoryPolicy(
        settings.history_max_messages,
        settings.history_token_budget,
        settings.history_chars_per_token,
        settings.conversation_preview_chars,
    )
    lease = timedelta(seconds=settings.run_max_seconds + settings.conversation_lock_buffer_s)
    policy = ConversationPolicy(retention, history, lease)
    repositories = container.repositories
    return ConversationService(
        repositories.conversations, repositories.feedback, container.clock, policy
    )


def chat_service(
    container: Container,
    quota: QuotaService,
    conversations: ConversationService,
    run_max_seconds: float,
    uploads: UploadService | None = None,
) -> ChatService:
    return ChatService(
        ChatDependencies(
            pipeline=container.pipeline,
            meter=container.meter,
            clock=container.clock,
            new_event_sink=container.new_event_sink,
            run_log=container.repositories.run_log,
            quota=quota,
            daily_cost=container.repositories.daily_cost,
            conversations=conversations,
            screener=Screener(container.input_guard),
            uploads=uploads,
            run_max_seconds=run_max_seconds,
        )
    )


def feedback_service(container: Container) -> FeedbackService:
    repositories = container.repositories
    return FeedbackService(repositories.run_log, repositories.feedback, container.clock)


def upload_service(container: Container, quota: QuotaService, settings: Settings) -> UploadService:
    reader = AttachmentReader(
        container.vision_ocr,
        ReaderSettings(
            settings.attachment_min_text_chars,
            settings.attachment_render_dpi,
            settings.attachment_ocr_concurrency,
            settings.attachment_ocr_max_pages,
        ),
    )
    documents = container.repositories.documents
    ingestor = Ingestor(
        reader,
        container.file_store,
        documents,
        IngestSettings(settings.attachment_chars_per_token),
        CostBooking(container.meter, container.repositories.daily_cost, container.clock),
    )
    limits = UploadLimits(
        settings.upload_max_bytes, settings.upload_max_pages, settings.upload_max_image_pixels
    )
    return UploadService(
        documents,
        container.file_store,
        quota,
        ingestor,
        container.clock,
        limits,
        timedelta(hours=settings.attachment_ttl_hours),
        settings.attachment_direct_max_tokens,
    )
