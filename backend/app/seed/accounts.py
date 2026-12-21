"""Create the two accounts from the SEED_* variables, and in development a mail channel.

    python -m app.seed.accounts [--reset-passwords]

Passwords are hashed with Argon2id and never printed. Existing accounts keep their password
unless --reset-passwords is given.
"""

import argparse
import asyncio
import sys

from pydantic import EmailStr, SecretStr, TypeAdapter, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import security
from app.core.config import get_settings, is_placeholder
from app.core.passwords import password_problems
from app.db.models import NotificationChannel, NotificationRule, User
from app.db.models.enums import Role
from app.db.session import dispose_engine, session_factory
from app.services.rules import sync_catalogue


def say(message: str) -> None:
    sys.stdout.write(message + "\n")


async def seed_account(
    db: AsyncSession, role: Role, username: str, email: str, password: SecretStr, reset: bool
) -> None:
    """Create one account from the environment, or explain which variables are missing."""
    label = f"SEED_{role.upper()}"
    name = username.strip().lower()
    user = await db.scalar(select(User).where(User.username == name)) if name else None
    if user is not None and not reset:
        return
    value = password.get_secret_value()
    if not name or is_placeholder(value):
        say(f"  {role} account skipped: set {label}_USERNAME, _EMAIL and _PASSWORD in .env.")
        return
    problems = password_problems(value, name)
    if problems:
        say(f"  {role} account skipped: {label}_PASSWORD {', '.join(problems)}.")
        return
    if user is not None:
        user.password_hash = security.hash_password(value)
        user.failed_login_count, user.locked_until = 0, None
        say(f"  {role} password reset from the environment.")
        return
    try:
        TypeAdapter(EmailStr).validate_python(email)
    except ValidationError:
        say(f"  {role} account skipped: {label}_EMAIL is not a valid address.")
        return
    db.add(
        User(
            username=name,
            email=email,
            full_name="Seed administrator" if role is Role.admin else "Seed analyst",
            role=role,
            password_hash=security.hash_password(value),
        )
    )
    say(f"  {role} account created.")


async def seed_accounts(db: AsyncSession, reset: bool) -> None:
    s = get_settings()
    for role, name, email, password in (
        (Role.admin, s.seed_admin_username, s.seed_admin_email, s.seed_admin_password),
        (Role.analyst, s.seed_analyst_username, s.seed_analyst_email, s.seed_analyst_password),
    ):
        await seed_account(db, role, name, email, password, reset)
    await db.commit()


async def seed_channel(db: AsyncSession) -> None:
    """In development every High or Critical alert goes to the Mailpit inbox."""
    settings = get_settings()
    if settings.is_production or await db.scalar(select(NotificationChannel.id).limit(1)):
        return
    channel = NotificationChannel(
        kind="email",
        name="Security desk",
        target=settings.seed_admin_email or "desk@example.com",
        format="securewatch",
    )
    db.add(channel)
    await db.flush()
    db.add(NotificationRule(channel_id=channel.id, min_severity="high"))
    await db.commit()


async def run(reset_passwords: bool = False) -> None:
    try:
        async with session_factory()() as db:
            await sync_catalogue(db)
            await db.commit()
            await seed_accounts(db, reset_passwords)
            await seed_channel(db)
    finally:
        await dispose_engine()


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.seed.accounts")
    parser.add_argument(
        "--reset-passwords", action="store_true", help="set both passwords from the environment"
    )
    asyncio.run(run(parser.parse_args().reset_passwords))


if __name__ == "__main__":
    main()
