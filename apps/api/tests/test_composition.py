"""The composition root builds a working container from settings."""

import subprocess
import sys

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
        Settings.model_validate({"embedder_provider": "unknown"})


def test_app_starts_without_the_experiments_group() -> None:
    # A None entry in sys.modules makes `import pyvi` fail, as in the production image.
    code = "import sys; sys.modules['pyvi'] = None; import app.main"
    subprocess.run([sys.executable, "-c", code], check=True)


def test_agentic_search_is_off_by_default_and_can_be_turned_on() -> None:
    defaults = Settings.model_validate({})
    assert defaults.agentic is False
    assert (defaults.agent_prompt_version, defaults.max_search_calls) == ("plan-v0", 3)
    assert build_container(Settings.model_validate({"agentic": True})).pipeline.agent


def test_agentic_search_refuses_other_retrieval_experiments() -> None:
    with pytest.raises(ValueError, match="dense or hybrid"):
        build_container(Settings.model_validate({"agentic": True, "rewrite_mode": "rewrite"}))
