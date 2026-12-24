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
    oracle_schema: str = ""

    # Optional live Oracle override loaded from .oracle.local (kept separate so
    # compose.laptop.yml defaults never clobber it and laptop_setup stays isolated).
    live_reporting_backend: str = ""
    live_oracle_user: str = ""
    live_oracle_password: str = ""
    live_oracle_dsn: str = ""
    live_oracle_schema: str = ""

    def model_post_init(self, __context) -> None:
        if (
            self.live_reporting_backend.strip().lower() == "oracle"
            and self.live_oracle_dsn.strip()
            and self.live_oracle_user.strip()
            and self.live_oracle_password
        ):
            self.reporting_backend = "oracle"
            self.oracle_dsn = self.live_oracle_dsn.strip()
            self.oracle_user = self.live_oracle_user.strip()
            self.oracle_password = self.live_oracle_password
            self.oracle_schema = self.live_oracle_schema.strip()

    # Multi-MCP & introspection layer (internal Docker private network)
    mcp_enabled: bool = False
    mcp_gateway_enabled: bool = False
    mcp_gateway_url: str = "http://mcp-gateway:8100/mcp"
    mcp_shared_secret: str = ""
    mcp_timeout_seconds: float = 10.0
    mcp_reporting_url: str = "http://mcp-reporting:8101/mcp"
    mcp_credit_risk_url: str = "http://mcp-credit-risk:8102/mcp"
    mcp_workspace_ui_url: str = "http://mcp-workspace-ui:8103/mcp"
    mcp_compliance_url: str = "http://mcp-compliance-profile:8104/mcp"
    mcp_oracle_search_url: str = "http://mcp-oracle-search:8105/mcp"
    mcp_query_planner_url: str = "http://mcp-query-planner:8106/mcp"
    mcp_retrieval_url: str = "http://mcp-retrieval:8107/mcp"
    mcp_verification_url: str = "http://mcp-verification:8108/mcp"
    mcp_email_url: str = "http://mcp-email:8109/mcp"
    mcp_email_writer_url: str = "http://mcp-email-writer:8110/mcp"
    mcp_email_verifier_url: str = "http://mcp-email-verifier:8111/mcp"
    introspection_enabled: bool = False
    introspection_llm_enabled: bool = False
    introspection_timeout_seconds: float = 45.0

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
