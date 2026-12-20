"""Create a verified account for local development.

Usage: uv run python -m scripts.seed
"""

import asyncio

from app.core.config import Environment, get_settings
from app.core.db import Database
from app.core.security import hash_password
from app.modules.users.service import UserService
from app.modules.workspaces.service import create_personal_workspace

EMAIL = "demo@example.com"
PASSWORD = "local development"  # noqa: S105


async def main() -> None:
    settings = get_settings()
    if settings.environment is not Environment.LOCAL:
        raise SystemExit("The seed account has a public password. It is for local use only.")
    database = Database(settings)
    async with database.unit_of_work() as session:
        users = UserService(session)
        user_id = await users.register(
            email=EMAIL, password_hash=await hash_password(PASSWORD), display_name="Demo"
        )
        if user_id is not None:
            user = await users.require(user_id)
            users.mark_email_verified(user)
            await create_personal_workspace(session, user)
    await database.dispose()
    print(f"Log in with {EMAIL} / {PASSWORD}")  # noqa: T201


if __name__ == "__main__":
    asyncio.run(main())
