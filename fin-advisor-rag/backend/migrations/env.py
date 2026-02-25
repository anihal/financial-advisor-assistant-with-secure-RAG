from __future__ import annotations

import asyncio
import re
from logging.config import fileConfig

from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine

from alembic import context

# ---------------------------------------------------------------------------
# Alembic config object
# ---------------------------------------------------------------------------
config = context.config

# Wire up Python logging from alembic.ini
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# ---------------------------------------------------------------------------
# Import our models so Alembic can detect schema changes for autogenerate.
# Both Base.metadata and all mapped classes must be imported here.
# ---------------------------------------------------------------------------
from app.core.config import get_settings  # noqa: E402
from app.db.models import Base  # noqa: E402  (imports Document, DocumentChunk, AuditLog)

target_metadata = Base.metadata

# ---------------------------------------------------------------------------
# Resolve the database URL from our Settings (overrides alembic.ini value)
# ---------------------------------------------------------------------------
_settings = get_settings()

# Alembic uses a *sync* URL for offline mode; asyncpg → psycopg2 swap.
_ASYNC_URL = _settings.DATABASE_URL
_SYNC_URL = re.sub(r"^postgresql\+asyncpg", "postgresql", _ASYNC_URL)


# ---------------------------------------------------------------------------
# Offline mode  (generates SQL script without a live DB connection)
# ---------------------------------------------------------------------------
def run_migrations_offline() -> None:
    context.configure(
        url=_SYNC_URL,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        # Render CREATE EXTENSION and Vector columns correctly
        include_schemas=False,
    )
    with context.begin_transaction():
        context.run_migrations()


# ---------------------------------------------------------------------------
# Online mode  (async engine → sync connection hand-off for Alembic)
# ---------------------------------------------------------------------------
def do_run_migrations(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,      # detect column type changes
        compare_server_default=True,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """Create an async engine, acquire a connection, run migrations."""
    connectable = create_async_engine(_ASYNC_URL, poolclass=pool.NullPool)

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
