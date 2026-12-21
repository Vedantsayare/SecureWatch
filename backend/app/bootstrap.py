"""One-shot start-up job: role, migrations, grants and, when allowed, the seed."""

import asyncio
import sys

from app.core.config import get_settings
from app.db.bootstrap import prepare_database
from app.db.session import dispose_engine, session_factory
from app.seed import accounts
from app.services.rules import sync_catalogue


async def _rules_only() -> None:
    async with session_factory()() as db:
        await sync_catalogue(db)
        await db.commit()
    await dispose_engine()


def main() -> None:
    settings = get_settings()
    prepare_database(
        settings.database_url.get_secret_value(),
        settings.app_db_user,
        settings.app_db_password.get_secret_value(),
    )
    sys.stdout.write("Database is ready.\n")
    if settings.app_env == "development" or settings.seed_on_startup:
        sys.stdout.write("Seed accounts:\n")
        asyncio.run(accounts.run())
    else:
        asyncio.run(_rules_only())


if __name__ == "__main__":
    main()
