"""Application settings from environment variables (.env)."""

from datetime import date, datetime
from functools import lru_cache
from zoneinfo import ZoneInfo

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=("../.env", ".env"), extra="ignore")

    app_env: str = "local"
    app_timezone: str = "Asia/Kolkata"
    database_url: str = "postgresql+psycopg://bricksprime:change-me-local-only@localhost:5432/bricksprime"
    cors_origins: str = "http://localhost:3000"

    clerk_jwks_url: str = ""
    clerk_issuer: str = ""
    clerk_authorized_parties: str = "http://localhost:3000"
    clerk_webhook_signing_secret: str = ""

    # Local development only: sign in as this ERP user (email) without Clerk. See auth.py.
    # The app refuses to start when it is set and app_env is not "local".
    dev_auth_user: str = ""

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def authorized_party_list(self) -> list[str]:
        return [p.strip() for p in self.clerk_authorized_parties.split(",") if p.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


def business_today() -> date:
    """Today in the business time zone (Asia/Kolkata), for business dates."""
    return datetime.now(ZoneInfo(get_settings().app_timezone)).date()
