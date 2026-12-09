"""Composition root: the only place that knows concrete adapter classes."""

from app.composition.ai import build_agent
from app.composition.container import Container, api_caps, build_container
from app.composition.services import chat_service

__all__ = ["Container", "api_caps", "build_agent", "build_container", "chat_service"]
