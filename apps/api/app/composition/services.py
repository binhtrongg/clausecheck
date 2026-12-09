"""Application services, built from the container's ports."""

from app.chat.service import ChatDependencies, ChatService
from app.composition.container import Container
from app.quota.service import QuotaService


def chat_service(container: Container, quota: QuotaService) -> ChatService:
    return ChatService(
        ChatDependencies(
            pipeline=container.pipeline,
            meter=container.meter,
            clock=container.clock,
            new_event_sink=container.new_event_sink,
            run_log=container.repositories.run_log,
            quota=quota,
            daily_cost=container.repositories.daily_cost,
        )
    )
