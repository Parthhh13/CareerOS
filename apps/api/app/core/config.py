"""Application configuration via pydantic-settings.

Loaded from environment and .env at the repo root (apps/api/.env also supported).
"""
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[4]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(ROOT / ".env", ROOT / "apps/api/.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- App ---
    app_env: str = "dev"
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    log_level: str = "INFO"

    # --- Database ---
    database_url: str = Field(
        default="postgresql+psycopg://careeros:careeros@localhost:5432/careeros",
    )

    # --- Model routing (doc section 5) ---
    llm_base_url: str = "http://localhost:8000/v1"
    llm_api_key: str = "change-me"
    llm_model: str = "local-model-name"
    embedding_base_url: str = ""
    embedding_api_key: str = ""
    embedding_model: str = "nomic-embed-text"
    cloud_model: str = ""
    cloud_api_key: str = ""
    vision_model: str = ""

    # --- Orchestrator ---
    autonomy_level: int = 2

    # --- Scheduler ---
    discovery_schedule: str = "08:30"  # daily discovery run (Asia/Kolkata)

    # --- Storage ---
    storage_dir: str = str(ROOT / "storage")

    @property
    def llm_configured(self) -> bool:
        return bool(self.llm_base_url) and self.llm_api_key != "change-me"

    @property
    def embedding_effective_base_url(self) -> str:
        return self.embedding_base_url or self.llm_base_url

    @property
    def embedding_effective_api_key(self) -> str:
        return self.embedding_api_key or self.llm_api_key


@lru_cache
def get_settings() -> Settings:
    return Settings()
