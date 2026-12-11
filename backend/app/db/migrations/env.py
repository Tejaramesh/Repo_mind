"""Alembic environment (T027). Migrations connect as the owner role, never as repomind_app."""

import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine

from app.db.models import metadata

config = context.config
if config.config_file_name is not None:
    # disable_existing_loggers=False: the app logger must survive in-process migrations.
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = metadata


def _owner_url() -> str:
    url = os.environ.get("DATABASE_OWNER_URL") or os.environ.get("TEST_OWNER_URL")
    if not url:
        raise RuntimeError("DATABASE_OWNER_URL is not set")
    return url


def run_migrations_online() -> None:
    engine = create_engine(_owner_url())
    with engine.begin() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


run_migrations_online()
