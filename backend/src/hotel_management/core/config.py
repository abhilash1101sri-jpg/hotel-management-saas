from __future__ import annotations

from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url


class Settings(BaseSettings):
    app_name: str = "Hotel Management API"
    environment: str = "development"
    database_url: str | None = None
    migration_database_url: str | None = None
    worker_database_url: str | None = None
    local_admin_database_url: str | None = None
    local_password_reset_enabled: bool = False
    cors_origins: list[str] = Field(default_factory=list)
    applicationinsights_connection_string: str | None = None
    access_token_secret: str | None = None
    payment_webhook_secret: str | None = None
    access_token_ttl_seconds: int = 300
    refresh_token_ttl_days: int = 30
    cookie_domain: str | None = None
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_from_email: str | None = None
    password_reset_url: str | None = None
    azure_storage_account_url: str | None = None
    azure_storage_connection_string: str | None = None
    azure_storage_container: str = "website-media"
    azure_report_container: str = "company-reports"
    stripe_secret_key: str | None = None
    stripe_webhook_secret: str | None = None
    stripe_success_url: str | None = None
    stripe_cancel_url: str | None = None

    @field_validator("access_token_secret", mode="before")
    @classmethod
    def require_strong_access_token_secret(cls, secret: str | None) -> str | None:
        if secret == "":
            return None
        if secret is not None and len(secret) < 32:
            raise ValueError("ACCESS_TOKEN_SECRET must contain at least 32 characters.")
        return secret

    @field_validator("payment_webhook_secret", mode="before")
    @classmethod
    def require_strong_payment_webhook_secret(cls, secret: str | None) -> str | None:
        if secret == "":
            return None
        if secret is not None and len(secret) < 32:
            raise ValueError("PAYMENT_WEBHOOK_SECRET must contain at least 32 characters.")
        return secret

    @field_validator("cookie_domain", mode="before")
    @classmethod
    def normalize_cookie_domain(cls, domain: str | None) -> str | None:
        return domain or None

    @field_validator("access_token_ttl_seconds")
    @classmethod
    def validate_access_token_ttl(cls, ttl: int) -> int:
        if not 60 <= ttl <= 900:
            raise ValueError("ACCESS_TOKEN_TTL_SECONDS must be between 60 and 900.")
        return ttl

    @field_validator("refresh_token_ttl_days")
    @classmethod
    def validate_refresh_token_ttl(cls, ttl: int) -> int:
        if not 1 <= ttl <= 90:
            raise ValueError("REFRESH_TOKEN_TTL_DAYS must be between 1 and 90.")
        return ttl

    @field_validator("smtp_port")
    @classmethod
    def validate_smtp_port(cls, port: int) -> int:
        if not 1 <= port <= 65535:
            raise ValueError("SMTP_PORT must be between 1 and 65535.")
        return port

    @field_validator("cors_origins")
    @classmethod
    def reject_wildcard_cors_origins(cls, origins: list[str]) -> list[str]:
        if "*" in origins:
            raise ValueError("CORS_ORIGINS must list explicit origins; '*' is not allowed.")
        return origins

    def ensure_separate_database_roles(self) -> None:
        configured_urls = {
            "runtime": self.database_url,
            "migrator": self.migration_database_url,
            "worker": self.worker_database_url,
            "local_admin": self.local_admin_database_url,
        }
        usernames = {
            role: make_url(database_url).username
            for role, database_url in configured_urls.items()
            if database_url
        }
        if len(set(usernames.values())) != len(usernames):
            raise RuntimeError(
                "Runtime, migration, worker, and local-admin database URLs must use separate roles."
            )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
