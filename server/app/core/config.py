from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def _project_root() -> Path:
    """Project root (claude_code_ios_client/), for loading .env."""
    return Path(__file__).resolve().parent.parent.parent.parent


class Settings(BaseSettings):
    app_name: str = "Claude Code Proxy"
    debug: bool = False
    host: str = "0.0.0.0"
    port: int = 4096

    workspace_root: str = "."
    session_timeout_seconds: int = 3600
    permission_timeout_seconds: int = 300
    max_sessions: int = 10

    # Anthropic / Claude Agent SDK (from .env, explicit aliases for ANTHROPIC_* vars)
    anthropic_api_key: str | None = Field(default=None, validation_alias="ANTHROPIC_API_KEY")
    anthropic_auth_token: str | None = Field(default=None, validation_alias="ANTHROPIC_AUTH_TOKEN")
    anthropic_base_url: str | None = Field(default=None, validation_alias="ANTHROPIC_BASE_URL")
    api_timeout_ms: int = Field(default=300_000, validation_alias="API_TIMEOUT_MS")
    claude_code_disable_nonessential_traffic: str = Field(
        default="1", validation_alias="CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"
    )

    model_config = SettingsConfigDict(
        env_prefix="CLAUDE_",
        env_file=[".env", str(_project_root() / ".env")],
        extra="ignore",
        env_file_encoding="utf-8",
    )


settings = Settings()


def get_anthropic_api_key() -> str | None:
    """API key for Anthropic SDK. Prefers ANTHROPIC_API_KEY, fallback to ANTHROPIC_AUTH_TOKEN."""
    return settings.anthropic_api_key or settings.anthropic_auth_token
