"""The composition root builds a working container from settings."""

import pytest
from pydantic import ValidationError

from app.composition import build_container
from app.config import Settings


def test_default_settings_build_offline_adapters() -> None:
    container = build_container(Settings.model_validate({}))
    assert container.embedder.model_id.startswith("fake/")
    assert container.reranker.model_id == "none"
    assert container.clock is not None


def test_unknown_adapter_name_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings.model_validate({"embedder": "openrouter"})
