"""Alembic environment. Runs with the owner role in DATABASE_URL."""

import os

from sqlalchemy import create_engine, pool

from alembic import context
from app.db.models import AuditLog

target_metadata = AuditLog.metadata


def run() -> None:
    url = context.config.attributes.get("url") or os.environ["DATABASE_URL"]
    engine = create_engine(url, poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
        with context.begin_transaction():
            context.run_migrations()


run()
