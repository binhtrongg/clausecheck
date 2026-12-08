"""Settings read from environment variables (prefix CLAUSECHECK_) or a local .env file.

Each component selects its adapter by name. Only "fake" and local options exist for now;
real adapters are added with their own steps.
"""

from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="CLAUSECHECK_", env_file=".env", extra="ignore")

    embedder: Literal["fake"] = "fake"
    embedder_dim: int = 8
    reranker: Literal["none"] = "none"
    sparse_index: Literal["memory"] = "memory"
    vector_store: Literal["memory"] = "memory"
    llm: Literal["fake"] = "fake"
    vision_ocr: Literal["fake"] = "fake"
    clock: Literal["system"] = "system"
    file_store: Literal["memory"] = "memory"
