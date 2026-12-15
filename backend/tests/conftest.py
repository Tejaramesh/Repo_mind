"""Shared test harness (T043).

Requires two environment variables, so isolation tests cannot skip silently:
  TEST_OWNER_URL     owner role (migrations, fixtures). Example: postgresql+psycopg://postgres:...@localhost:5432/repomind_test (never the app database)
  TEST_DATABASE_URL  application role repomind_app on the same database.
  TEST_APP_PASSWORD  password set for repomind_app at test start (never committed).
"""

import os
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import pytest
import pytest_asyncio
from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_engine, text

BACKEND_DIR = Path(__file__).resolve().parents[1]

_REQUIRED = ("TEST_OWNER_URL", "TEST_DATABASE_URL", "TEST_APP_PASSWORD")
_missing = [name for name in _REQUIRED if not os.environ.get(name)]
if _missing:
    raise RuntimeError(f"Missing test environment variables: {', '.join(_missing)}")

# Application settings for tests. Secrets here are throwaway values used only in the test process.
os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]
os.environ["DATABASE_OWNER_URL"] = os.environ["TEST_OWNER_URL"]
os.environ.setdefault("SESSION_SIGNING_KEY", "test-session-key-not-secret")
os.environ.setdefault("LOG_HASH_KEY", "test-log-hash-key-not-secret")
os.environ.setdefault("GITHUB_APP_CLIENT_ID", "test-client-id")
os.environ.setdefault("GITHUB_APP_CLIENT_SECRET", "test-client-secret")
os.environ.setdefault("GITHUB_OAUTH_REDIRECT_URL", "http://testserver/auth/github/callback")
os.environ.setdefault("FRONTEND_ORIGIN", "https://repomind.example")
os.environ.setdefault("FRONTEND_PREVIEW_PROJECT", "repomind-web")
os.environ.setdefault("APP_ENV", "development")

from app.config import get_settings  # noqa: E402

get_settings.cache_clear()

OWNER_A = "1001"
OWNER_B = "1002"

TABLES_TO_TRUNCATE = (
    "dependency_links",
    "staging_dependency_links",
    "chunks",
    "staging_chunks",
    "revoked_sessions",
    "index_jobs",
    "conversation_turns",
    "conversations",
    "repositories",
    "api_tokens",
    "auth_codes",
    "users",
)


@pytest.fixture(scope="session")
def owner_engine():
    engine = create_engine(os.environ["TEST_OWNER_URL"])
    yield engine
    engine.dispose()


@pytest.fixture(scope="session", autouse=True)
def migrated_database(owner_engine) -> Iterator[None]:
    """Apply migrations once per session as the owner role, then set the app role's password."""
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "app" / "db" / "migrations"))
    cwd = os.getcwd()
    os.chdir(BACKEND_DIR)
    try:
        command.upgrade(cfg, "head")
    finally:
        os.chdir(cwd)
    from psycopg import sql

    with owner_engine.begin() as conn:
        raw = conn.connection.dbapi_connection
        with raw.cursor() as cur:
            cur.execute(
                sql.SQL("ALTER ROLE repomind_app LOGIN PASSWORD {}").format(
                    sql.Literal(os.environ["TEST_APP_PASSWORD"])
                )
            )
    yield


@pytest.fixture(autouse=True)
def clean_tables(owner_engine) -> Iterator[None]:
    """Truncate owner tables before each test. The owner role bypasses RLS."""
    with owner_engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {', '.join(TABLES_TO_TRUNCATE)} RESTART IDENTITY CASCADE"))
    yield


@pytest.fixture
def providers():
    from app.main import Providers
    from tests.fakes.embeddings import FakeEmbeddingClient
    from tests.fakes.generation import FakeGenerationClient
    from tests.fakes.github import FakeCloner, FakeVisibilityChecker

    return Providers(
        embedding=FakeEmbeddingClient(),
        generation=FakeGenerationClient(),
        visibility=FakeVisibilityChecker(),
        cloner=FakeCloner(),
    )


@pytest.fixture
def app(providers):
    from app.main import create_app

    return create_app(get_settings(), providers)


@pytest_asyncio.fixture
async def client(app) -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as c:
        yield c


@pytest.fixture
def seed_users(owner_engine):
    """Create the two test users (owners A and B) as rows in users."""
    from app.db import access

    access.upsert_user(OWNER_A, "owner-a")
    access.upsert_user(OWNER_B, "owner-b")
    return OWNER_A, OWNER_B


@pytest.fixture
def session_for():
    from app.auth import sessions

    def _mint(owner_id: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {sessions.issue_session(owner_id)}"}

    return _mint


@pytest.fixture
def pat_for():
    import uuid

    from app.auth import api_tokens
    from app.db import access

    def _mint(owner_id: str) -> dict[str, str]:
        token = api_tokens.generate_token()
        access.insert_api_token(owner_id, uuid.uuid4(), api_tokens.hash_token(token), "test")
        return {"Authorization": f"Bearer {token}"}

    return _mint
