"""Tests never touch the development database.

The tests migrate, downgrade and fill a database, so they run against `<name>_test` on the same PostgreSQL server
(created here when missing). The development database in DATABASE_URL (accounts, loaded FDC data, catalogue) is left
alone. This runs before any test module imports the app, so every settings read sees the test URL.
"""

import asyncio
import os

from sqlalchemy.engine import make_url


def _use_test_database() -> None:
    url = os.environ.get("DATABASE_URL")
    if not url:
        return
    parsed = make_url(url)
    name = parsed.database or "humantwin"
    if name.endswith("_test"):
        return
    test_name = f"{name}_test"
    os.environ["DATABASE_URL"] = parsed.set(database=test_name).render_as_string(hide_password=False)

    async def ensure() -> None:
        import asyncpg  # type: ignore[import-untyped]

        admin = parsed.set(drivername="postgresql", database="postgres").render_as_string(hide_password=False)
        conn = await asyncpg.connect(admin, timeout=3)
        try:
            if not await conn.fetchval("SELECT 1 FROM pg_database WHERE datname = $1", test_name):
                await conn.execute(f'CREATE DATABASE "{test_name}"')
        finally:
            await conn.close()

    try:
        asyncio.run(ensure())
    except Exception:  # noqa: S110 - services down: the integration tests skip themselves
        pass


_use_test_database()
