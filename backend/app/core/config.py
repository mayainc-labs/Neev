"""Application settings from environment variables (.env)."""

from datetime import date, datetime
from functools import lru_cache
from zoneinfo import ZoneInfo

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=("../.env", ".env"), extra="ignore")

    app_env: str = "local"
    app_timezone: str = "Asia/Kolkata"
    database_url: str = "postgresql+psycopg://neev:change-me-local-only@localhost:5432/neev"
    # The app works as this database role, so Row-Level Security applies. Empty: no change of role.
    database_app_role: str = "neev_app"
    database_host: str = ""
    database_port: int = 5432
    database_user: str = ""
    database_password: str = ""
    database_name: str = ""
    cors_origins: str = "http://localhost:3000"

    clerk_jwks_url: str = ""
    clerk_issuer: str = ""
    clerk_authorized_parties: str = "http://localhost:3000"
    clerk_webhook_signing_secret: str = ""

    # Local development only: sign in as one of these emails (comma-separated) without Clerk. See auth.py.
    # The app refuses to start when it is set and app_env is not "local".
    dev_auth_user: str = ""
    # The super admins of the platform (comma-separated emails). They invite directors (Platform screen).
    platform_admin_emails: str = ""
    # Optional. With it, Neev makes a Clerk invitation (sign-up link) for a person without an account.
    clerk_secret_key: str = ""
    # Outgoing email (app/core/email.py): "log", "smtp", or "ses".
    email_backend: str = "log"
    email_from: str = ""  # for example: Neev <no-reply@mail.example.com>. smtp: the default is the SMTP user.
    email_reply_to: str = ""
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""  # a secret: an SSM SecureString on the server, never in git
    ses_configuration_set: str = ""
    ses_region: str = "ap-southeast-2"
    # The public address of the web app, for the links in invitations.
    app_url: str = "http://localhost:3000"

    @property
    def dev_auth_emails(self) -> set[str]:
        return {e.strip().lower() for e in self.dev_auth_user.split(",") if e.strip()}

    @property
    def platform_admins(self) -> set[str]:
        return {e.strip().lower() for e in self.platform_admin_emails.split(",") if e.strip()}

    provisional_posting_enabled: bool = False

    @property
    def allows_provisional_posting(self) -> bool:
        return self.app_env in {"local", "demo"} and self.provisional_posting_enabled

    @model_validator(mode="after")
    def resolve_database_url(self) -> "Settings":
        if "database_url" in self.model_fields_set:
            return self
        parts = (self.database_host, self.database_user, self.database_password, self.database_name)
        if not any(parts):
            return self
        if not all(parts):
            raise ValueError("Set DATABASE_HOST, DATABASE_USER, DATABASE_PASSWORD, and DATABASE_NAME together")
        self.database_url = URL.create(
            "postgresql+psycopg",
            username=self.database_user,
            password=self.database_password,
            host=self.database_host,
            port=self.database_port,
            database=self.database_name,
        ).render_as_string(hide_password=False)
        return self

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
