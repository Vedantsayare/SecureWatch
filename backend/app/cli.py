"""Command line tools: python -m app.cli create-user --role admin"""

import argparse
import asyncio
import getpass
import sys

from pydantic import ValidationError

from app.core.config import describe_errors
from app.core.errors import AppError
from app.db.models.enums import Role
from app.db.session import dispose_engine, session_factory
from app.schemas.identity import UserCreate
from app.services import audit
from app.services.users import add_user


async def create_user(data: UserCreate) -> None:
    try:
        async with session_factory()() as db:
            user = await add_user(db, data)
            audit.write(
                db,
                "user.create",
                actor_id=None,
                actor_username="cli",
                ip=None,
                user_agent="command line",
                target=("user", user.id),
                details={"username": user.username, "role": user.role, "email": user.email},
            )
            await db.commit()
    finally:
        await dispose_engine()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create-user", help="Create an account; asks for the password")
    create.add_argument("--role", choices=[r.value for r in Role], required=True)
    create.add_argument("--username")
    create.add_argument("--email")
    create.add_argument("--full-name")
    args = parser.parse_args(argv)

    username = args.username or input("Username: ")
    email = args.email or input("Email: ")
    full_name = args.full_name or input("Full name: ")
    first = getpass.getpass("Password (hidden): ")
    if first != getpass.getpass("Repeat password: "):
        sys.stderr.write("The passwords do not match.\n")
        return 1
    try:
        data = UserCreate(
            username=username, email=email, full_name=full_name, role=args.role, password=first
        )
        asyncio.run(create_user(data))
    except ValidationError as exc:
        sys.stderr.write("\n".join(describe_errors(exc)) + "\n")
        return 1
    except AppError as exc:
        sys.stderr.write(exc.message + "\n")
        return 1
    sys.stdout.write(f"Created {args.role} account {data.username}.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
