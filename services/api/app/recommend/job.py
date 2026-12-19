"""RQ entry point for one recommendation (NFR02: 60 s budget). A failure or timeout always ends INCOMPLETE."""

import asyncio
import logging
import time
import uuid

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import get_settings
from app.db.models import Recommendation
from app.recommend.service import finish_incomplete, generate

log = logging.getLogger("humantwin.recommend")


async def _run(recommendation_id: uuid.UUID) -> str:
    engine = create_async_engine(get_settings().database_url)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    started = time.monotonic()
    try:
        try:
            async with sessions() as db:
                status = await asyncio.wait_for(
                    generate(db, recommendation_id), get_settings().recommendation_timeout_s
                )
        except Exception as exc:
            timeout = isinstance(exc, TimeoutError)
            log.error("recommendation failed", extra={"error": type(exc).__name__})  # no personal data in logs
            async with sessions() as db:
                rec = await db.get(Recommendation, recommendation_id)
                if rec is not None and rec.status in ("REQUESTED", "CANDIDATE"):
                    reason = "The check took too long." if timeout else "Something failed during the check."
                    await finish_incomplete(
                        db, rec, f"{reason} No meal is suggested from an unfinished check. Try again."
                    )
            status = "INCOMPLETE"
        log.info(
            "recommendation finished",
            extra={"recommendation_id": str(recommendation_id), "status": status,
                   "latency_ms": round(1000 * (time.monotonic() - started))},
        )  # fmt: skip
        return status
    finally:
        await engine.dispose()


def run_recommendation(recommendation_id: str) -> dict[str, str]:
    return {"status": asyncio.run(_run(uuid.UUID(recommendation_id)))}
