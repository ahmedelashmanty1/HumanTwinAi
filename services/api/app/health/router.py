import asyncio
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app import __version__
from app.db.session import get_session
from app.jobs.queue import redis_conn
from app.kg.bridge import get_kg
from app.media.storage import StorageService

router = APIRouter(prefix="/api/v1", tags=["health"])


class ServiceStatus(BaseModel):
    status: Literal["up", "down"]
    detail: dict[str, Any] = {}


class HealthOut(BaseModel):
    status: Literal["ok", "degraded"]
    version: str
    services: dict[str, ServiceStatus]


async def _database(session: AsyncSession) -> ServiceStatus:
    try:
        await asyncio.wait_for(session.execute(text("SELECT 1")), timeout=3)
        rev = (await session.execute(text("SELECT version_num FROM alembic_version"))).scalar_one_or_none()
        vec = (await session.execute(text("SELECT extversion FROM pg_extension WHERE extname='vector'"))).scalar()
        return ServiceStatus(status="up", detail={"migration": rev, "pgvector": vec})
    except Exception as exc:
        return ServiceStatus(status="down", detail={"error": type(exc).__name__})


def _redis() -> ServiceStatus:
    try:
        redis_conn().ping()
        return ServiceStatus(status="up")
    except Exception as exc:
        return ServiceStatus(status="down", detail={"error": type(exc).__name__})


def _storage() -> ServiceStatus:
    s = StorageService().status()
    return ServiceStatus(status=s.pop("status"), detail=s)


def _kg() -> ServiceStatus:
    s = get_kg().status()
    return ServiceStatus(status=s.pop("status"), detail=s)


@router.get("/health", response_model=HealthOut)
async def health(session: Annotated[AsyncSession, Depends(get_session)]) -> HealthOut:
    """Status of PostgreSQL, Redis, object storage and the knowledge graph (with its node counts)."""
    redis, storage, kg = await asyncio.gather(
        asyncio.to_thread(_redis), asyncio.to_thread(_storage), asyncio.to_thread(_kg)
    )
    services = {"database": await _database(session), "redis": redis, "storage": storage, "kg": kg}
    ok = all(s.status == "up" for s in services.values())
    return HealthOut(status="ok" if ok else "degraded", version=__version__, services=services)
