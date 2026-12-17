"""Shared helpers for tests that need the real services (PostgreSQL, Redis, MinIO)."""

import uuid
from typing import Any

from fastapi.testclient import TestClient


def services_up() -> bool:
    try:
        import asyncio

        import asyncpg  # type: ignore[import-untyped]
        from redis import Redis

        from app.core.config import get_settings

        s = get_settings()
        Redis.from_url(s.redis_url, socket_connect_timeout=1).ping()
        dsn = s.database_url.replace("postgresql+asyncpg", "postgresql")

        async def ping() -> None:
            conn = await asyncpg.connect(dsn, timeout=2)
            await conn.close()

        asyncio.run(ping())
        return True
    except Exception:
        return False


def clear_rate_limits() -> None:
    from redis import Redis

    from app.core.config import get_settings

    r = Redis.from_url(get_settings().redis_url)
    for key in r.scan_iter("rl:*"):
        r.delete(key)


PASSWORD = "correct horse battery"  # noqa: S105 - test-only password


def register(client: TestClient, name: str = "Test User") -> dict[str, Any]:
    """Create a fresh account; return the token response plus ready-made auth headers."""
    email = f"test-{uuid.uuid4().hex[:12]}@example.com"
    r = client.post("/api/v1/auth/register", json={"name": name, "email": email, "password": PASSWORD})
    assert r.status_code == 201, r.text
    body: dict[str, Any] = r.json()
    body["email"] = email
    body["headers"] = {"Authorization": f"Bearer {body['access_token']}"}
    return body


def key() -> dict[str, str]:
    return {"Idempotency-Key": uuid.uuid4().hex}


def load_reference_data() -> Any:
    """Load the committed FDC subset and the catalogue into the test database (idempotent upserts).

    Runs on its own engine and event loop, so it does not interfere with the app's engine inside TestClient.
    Returns the catalogue load report.
    """
    import asyncio

    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    from app.catalogue.loader import load_all
    from app.core.config import get_settings
    from app.kg.bridge import get_kg
    from app.nutrition.fdc_load import load_subset

    async def run() -> Any:
        engine = create_async_engine(get_settings().database_url)
        try:
            async with async_sessionmaker(engine)() as db, db.begin():
                await load_subset(db)
                return await load_all(db, get_kg())
        finally:
            await engine.dispose()

    return asyncio.run(run())
