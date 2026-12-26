import os
from pathlib import Path

import pytest
from dotenv import dotenv_values

_env = dotenv_values(Path(__file__).resolve().parents[1] / ".env")
TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL") or _env.get("TEST_DATABASE_URL")
DEV_DATABASE_URL = os.environ.get("DATABASE_URL") or _env.get("DATABASE_URL")

if TEST_DATABASE_URL:
    if TEST_DATABASE_URL == DEV_DATABASE_URL:
        # Tests TRUNCATE tables. Never let that touch the development database.
        raise pytest.UsageError("TEST_DATABASE_URL must differ from DATABASE_URL.")
    # Must happen before anything imports app.config / app.db
    os.environ["DATABASE_URL"] = TEST_DATABASE_URL


def _unavailable(reason: str):
    # In CI a missing database is a failure, locally it just skips the DB tests
    if os.environ.get("CI") == "true":
        pytest.fail(reason)
    pytest.skip(reason)


@pytest.fixture(scope="session")
def db_engine():
    if not TEST_DATABASE_URL:
        _unavailable("TEST_DATABASE_URL is not set")

    from sqlalchemy.exc import OperationalError

    from app.db import engine, init_db

    try:
        init_db()
    except OperationalError as exc:
        _unavailable(f"Test database unreachable: {exc.orig}")
    return engine


@pytest.fixture
def session(db_engine):
    """A database session on a clean database (tables emptied before each test)."""
    from sqlalchemy import text

    from app.db import SessionLocal

    with db_engine.begin() as conn:
        conn.execute(text("TRUNCATE documents, chunks, query_history, password_failures RESTART IDENTITY CASCADE"))
    with SessionLocal() as s:
        yield s


@pytest.fixture
def embedder():
    from tests.fakes import FakeEmbedder

    return FakeEmbedder()