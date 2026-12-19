import secrets

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application configuration loaded from environment variables or .env."""

    app_name: str = "PayFlow Control Center"
    database_url: str = "sqlite:///./payflow.db"
    n8n_webhook_url: str | None = None
    n8n_webhook_secret: str | None = None

    dashboard_username: str | None = None
    dashboard_password: str | None = None
    session_secret: str = Field(default_factory=lambda: secrets.token_urlsafe(32))

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
