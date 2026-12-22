"""Create the least-privilege role, run migrations and apply grants. Owner role only."""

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


def prepare_database(owner_url: str, app_user: str, app_password: str) -> None:
    dsn = owner_url.replace("postgresql+psycopg://", "postgresql://", 1)
    with psycopg.connect(dsn, autocommit=True) as conn:
        _ensure_app_role(conn, app_user, app_password)
        config = Config(str(BACKEND_ROOT / "alembic.ini"))
        config.attributes["url"] = owner_url
        command.upgrade(config, "head")
        _apply_grants(conn, app_user)
