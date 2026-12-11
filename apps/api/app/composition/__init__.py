"""Composition root: the only place that knows concrete adapter classes."""

from app.composition.ai import build_agent
from app.composition.auth import app_secret, build_auth, build_quota
from app.composition.container import Container, api_caps, build_container
from app.composition.services import (
    chat_service,
    consent_service,
    conversation_service,
    feedback_service,
    title_service,
    upload_service,
)

__all__ = [
    "Container",
    "api_caps",
    "app_secret",
    "build_agent",
    "build_auth",
    "build_container",
    "build_quota",
    "chat_service",
    "consent_service",
    "conversation_service",
    "feedback_service",
    "title_service",
    "upload_service",
]
