from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

_FIXTURES_INSTALLED = all(
    (Path(__file__).parent / relative).is_file()
    for relative in ("db/seed_demo.py", "db/demo_setup.py", "services/demo_credit.py")
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: Literal["development", "workstation", "production"] = "development"
    flask_secret_key: str = "dev-change-me-in-production"
    cors_origins: str = "http://localhost:5173,http://localhost:3000"

    # Postgres + pgvector (psycopg3 driver)
    postgres_url: str = "postgresql+psycopg://banking:banking@localhost:5432/banking_ai"
    postgres_dsn: str = "postgresql://banking:banking@localhost:5432/banking_ai"
    reporting_backend: Literal['oracle', 'postgres'] = 'oracle'

    # Redis cache
    redis_url: str = "redis://localhost:6379/0"
    cache_ttl_seconds: int = 300

    # Oracle DB (python-oracledb Thin mode - no Instant Client needed)
    oracle_user: str = ""
    oracle_password: str = ""
    oracle_dsn: str = ""  # e.g. host:1521/FREEPDB1

    # Staff authentication is mandatory in production and enabled by Compose.
    auth_enabled: bool = True
    agent_llm_enabled: bool = False
    agent_llm_models: dict[str, str] = Field(default_factory=dict)
    # Only isolated developer fixtures may expose a synthetic data source.
    demo_enabled: bool = False
    demo_only: bool = False

    # Optional inference. The Lite profile uses the 3B model for both Qwen roles.
    llm_base_url: str = "http://localhost:11434/v1"
    llm_api_key: str = "ollama"
    llm_model: str = "qwen2.5:7b"
    llm_answer_model: str = "qwen2.5:3b"
    llm_narrate_enabled: bool = False
    llm_timeout_seconds: float = 8.0
    llm_circuit_cooldown_seconds: float = 45.0
    embedding_model: str = "bge-m3:latest"
    embedding_dim: int = 1024
    embedding_base_url: str = "http://localhost:11434/api/embed"

    @property
    def developer_fixtures(self) -> bool:
        return self.app_env == "development" and self.demo_enabled and _FIXTURES_INSTALLED

    @property
    def model_profile(self) -> Literal["search", "lite", "full", "custom"]:
        """Derive the configured profile from the effective environment at runtime."""
        if not self.agent_llm_enabled:
            return "custom" if self.llm_narrate_enabled else "search"
        if (
            self.agent_llm_models
            or self.embedding_model != "bge-m3:latest"
            or self.embedding_dim != 1024
            or self.llm_answer_model != "qwen2.5:3b"
        ):
            return "custom"
        if self.llm_model == "qwen2.5:3b":
            return "lite"
        if self.llm_model == "qwen2.5:7b":
            return "full"
        return "custom"


settings = Settings()
