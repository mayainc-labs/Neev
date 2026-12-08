"""Database settings from a URL or separate environment fields."""

from sqlalchemy.engine import make_url

from app.core.config import Settings


def test_database_fields_build_url_with_escaped_password(monkeypatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    settings = Settings(
        _env_file=None,
        database_host="db.example.test",
        database_port=5433,
        database_user="neev",
        database_password="p@ss/word:1",  # noqa: S106 - The test checks URL escaping.
        database_name="neev_dev",
    )

    url = make_url(settings.database_url)
    assert (url.host, url.port, url.username, url.password, url.database) == (
        "db.example.test",
        5433,
        "neev",
        "p@ss/word:1",
        "neev_dev",
    )


def test_database_url_takes_priority_over_fields(monkeypatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    url = "postgresql+psycopg://other:secret@override.example.test:5432/other"
    settings = Settings(_env_file=None, database_url=url, database_host="db.example.test")

    assert settings.database_url == url


def test_provisional_posting_needs_an_explicit_demo_environment() -> None:
    assert Settings(_env_file=None, app_env="demo", provisional_posting_enabled=True).allows_provisional_posting
    production = Settings(_env_file=None, app_env="production", provisional_posting_enabled=True)
    assert not production.allows_provisional_posting
    assert not Settings(_env_file=None, app_env="demo", provisional_posting_enabled=False).allows_provisional_posting
