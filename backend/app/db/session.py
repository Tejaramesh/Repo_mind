"""Engine and owner-scoped transactions (T026).

The application connects as role repomind_app, which is neither a superuser nor the table owner.
owner_transaction sets app.owner_id for the transaction (SET LOCAL semantics via set_config), so
row-level security applies. system_transaction is used only by the two named exception functions.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import Connection, create_engine, text
from sqlalchemy.engine import Engine

from app.config import get_settings


def make_engine(url: str) -> Engine:
    return create_engine(url, pool_pre_ping=True, future=True)


@lru_cache
def get_engine() -> Engine:
    url = get_settings().database_url
    if not url:
        raise RuntimeError("DATABASE_URL is not set")
    return make_engine(url)


@contextmanager
def owner_transaction(owner_id: str, engine: Engine | None = None) -> Iterator[Connection]:
    """Open a transaction with app.owner_id set for row-level security."""
    if not owner_id:
        raise ValueError("owner_id is required")
    eng = engine or get_engine()
    with eng.begin() as conn:
        conn.execute(text("SELECT set_config('app.owner_id', :o, true)"), {"o": owner_id})
        yield conn


@contextmanager
def system_transaction(engine: Engine | None = None) -> Iterator[Connection]:
    """Open a transaction with no owner context. Only claim_next_job and token_by_hash use this."""
    eng = engine or get_engine()
    with eng.begin() as conn:
        yield conn
