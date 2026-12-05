"""Application configuration loaded from environment variables."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for the AIOps Incident Triage service."""

    gemini_api_key: str = ""
    llm_model: str = "gemini-3.5-flash-lite"
    log_level: str = "INFO"

    github_token: str = ""
    github_repo: str = ""
    github_base_branch: str = "main"
    slack_webhook_url: str = ""
    discord_webhook_url: str = ""
    k8s_log_tail_lines: int = 50

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
