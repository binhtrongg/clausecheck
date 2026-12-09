"""Application services, built from the container's ports."""

from datetime import timedelta

from app.chat.service import ChatDependencies, ChatService
from app.composition.container import Container
from app.config import Settings
from app.conversation.policy import HistoryPolicy, Retention
from app.conversation.service import ConversationService
from app.feedback.service import FeedbackService
from app.quota.service import QuotaService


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
    return ConversationService(
        container.repositories.conversations, container.clock, retention, history
    )


def chat_service(
    container: Container, quota: QuotaService, conversations: ConversationService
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
        )
    )


def feedback_service(container: Container) -> FeedbackService:
    repositories = container.repositories
    return FeedbackService(repositories.run_log, repositories.feedback, container.clock)
