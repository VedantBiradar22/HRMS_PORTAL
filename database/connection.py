import os
from pathlib import Path
from urllib.parse import quote_plus

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

# Always load .env located in the backend root directory
ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=ENV_PATH, override=False)


def _clean_env(value: str | None) -> str:
    if not value:
        return ""
    return value.strip().strip('"').strip("'").strip()


def _normalize_pg_url(url: str) -> str:
    cleaned = _clean_env(url)
    if not cleaned:
        return ""

    if cleaned.startswith("postgres://"):
        cleaned = "postgresql+psycopg2://" + cleaned[len("postgres://") :]
    elif cleaned.startswith("postgresql://") and "+psycopg2" not in cleaned:
        cleaned = "postgresql+psycopg2://" + cleaned[len("postgresql://") :]

    # Strip pgbouncer query flag if a transaction pooler URL is pasted
    cleaned = cleaned.replace("?pgbouncer=true&", "?").replace("&pgbouncer=true", "")
    if cleaned.endswith("?pgbouncer=true"):
        cleaned = cleaned[: -len("?pgbouncer=true")]

    return cleaned


def _build_database_url() -> str:
    for env_key in ("DATABASE_URL", "DIRECT_URL", "SUPABASE_DB_URL"):
        normalized = _normalize_pg_url(os.getenv(env_key))
        if normalized:
            return normalized

    db_host = _clean_env(os.getenv("DB_HOST")) or "aws-1-ap-northeast-2.pooler.supabase.com"
    db_port = _clean_env(os.getenv("DB_PORT")) or "5432"
    db_name = _clean_env(os.getenv("DB_NAME")) or "postgres"
    db_user = _clean_env(os.getenv("DB_USER")) or "postgres.eahhtmhrvesvzttckgzu"
    db_password = _clean_env(os.getenv("DB_PASSWORD"))

    # Guard against accidental local MySQL port 3307 when targeting Supabase
    if db_host in ("localhost", "127.0.0.1", "::1") and db_port == "3307":
        db_host = "aws-1-ap-northeast-2.pooler.supabase.com"
        db_port = "5432"
        db_name = "postgres"
        if not db_user or db_user == "root":
            db_user = "postgres.eahhtmhrvesvzttckgzu"

    if not db_password:
        raise RuntimeError(
            "Database configuration missing: set DATABASE_URL (or DB_PASSWORD) in .env or environment variables."
        )

    return (
        f"postgresql+psycopg2://{quote_plus(db_user)}:{quote_plus(db_password)}"
        f"@{db_host}:{db_port}/{db_name}"
    )


DATABASE_URL = _build_database_url()

engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=5,
    connect_args={"sslmode": "require"},
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()