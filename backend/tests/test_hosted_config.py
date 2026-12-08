from sqlalchemy.engine import make_url

from app.config import Settings


def test_marketplace_url_uses_installed_postgres_driver():
    settings = Settings(vercel=True, database_url="", postgres_url="postgres://user@host:5432/demo?sslmode=require")
    url = make_url(settings.db_url)
    assert url.drivername == "postgresql+psycopg"
    assert url.database == "demo"
    assert url.query["sslmode"] == "require"
    assert settings.public()["database"] == "postgres"


def test_vercel_requires_persistent_postgres():
    import pytest

    for url in ("", "sqlite:///local.db"):
        settings = Settings(vercel=True, database_url=url, postgres_url="")
        with pytest.raises(RuntimeError, match="persistent Postgres"):
            _ = settings.db_url
