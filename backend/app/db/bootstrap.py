"""Create the least-privilege role, run migrations and apply grants. Owner role only."""

import sys
from pathlib import Path

import psycopg
from alembic.config import Config
from psycopg import sql

from alembic import command

BACKEND_ROOT = Path(__file__).resolve().parents[2]


def _ensure_app_role(conn: psycopg.Connection, user: str, password: str) -> None:
    row = conn.execute(
        "select rolsuper or rolcreatedb or rolcreaterole or rolbypassrls from pg_roles"
        " where rolname = %s",
        (user,),
    ).fetchone()
    if row and row[0]:
        raise RuntimeError(f"The role {user} has more rights than the application may have.")
    # New roles get no superuser, database or role rights by default. Hosted databases such as
    # Neon refuse to name those attributes in ALTER ROLE, so an existing role only gets its
    # login and password refreshed, after the check above.
    verb = sql.SQL("alter") if row else sql.SQL("create")
    conn.execute(
        sql.SQL("{} role {} login password {}").format(
            verb, sql.Identifier(user), sql.Literal(password)
        )
    )


def _apply_grants(conn: psycopg.Connection, user: str) -> None:
    role = sql.Identifier(user)
    for statement in (
        "grant usage on schema public to {}",
        "grant select, insert, update, delete on all tables in schema public to {}",
        "grant usage, select on all sequences in schema public to {}",
        # The audit trail is append only.
        "revoke update, delete, truncate on audit_logs from {}",
        "revoke insert, update, delete, truncate on alembic_version from {}",
    ):
        conn.execute(sql.SQL(statement).format(role))


def _limit_waits(conn: psycopg.Connection) -> None:
    """Fail with an error instead of waiting forever on a lock another session holds."""
    conn.execute("set lock_timeout = '30s'")
    conn.execute("set statement_timeout = '120s'")


def _step(message: str) -> None:
    sys.stdout.write(f"Database setup: {message}\n")
    sys.stdout.flush()


def prepare_database(owner_url: str, app_user: str, app_password: str) -> None:
    dsn = owner_url.replace("postgresql+psycopg://", "postgresql://", 1)
    _step("connecting")
    with psycopg.connect(dsn, autocommit=True) as conn:
        _limit_waits(conn)
        _step("application role")
        _ensure_app_role(conn, app_user, app_password)
        _step("migrations")
        config = Config(str(BACKEND_ROOT / "alembic.ini"))
        config.attributes["url"] = owner_url
        command.upgrade(config, "head")
        _step("grants")
        _apply_grants(conn, app_user)
