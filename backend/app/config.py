from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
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

    # Keycloak OIDC (Authlib)
    auth_enabled: bool = False
    keycloak_server_metadata_url: str = (
        "http://localhost:8082/realms/banking/.well-known/openid-configuration"
    )
    keycloak_client_id: str = "banking-dashboard"
    keycloak_client_secret: str = ""

    # Models: Qwen 2.5 7B (OpenAI-compatible / Ollama / vLLM) + BGE Embeddings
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


settings = Settings()
