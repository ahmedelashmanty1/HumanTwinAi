"""Worker jobs for photo meals: run one analysis (NFR02: 30 s budget) and delete photos of abandoned drafts.

Runs in the RQ worker (and in-process in tests). Each run opens its own database engine, because the worker has no
web app and each job gets a fresh event loop.

    uv run python -m app.analyzer.job cleanup     # delete photos of drafts older than DRAFT_PHOTO_HOURS now
"""

import asyncio
import logging
import sys
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.analyzer.adapters import get_analyzer
from app.analyzer.base import PROMPT_VERSION, AnalyzerResult, IMealAnalyzer
from app.analyzer.mapping import map_predictions
from app.core.config import get_settings
from app.db.models import Meal, MealAnalysis
from app.kg.bridge import get_kg
from app.media.storage import StorageService

log = logging.getLogger("humantwin.analyzer")

# Tests replace this to use a fake model; production uses MEAL_ANALYZER from the environment.
ANALYZER_FACTORY: Callable[[], IMealAnalyzer | None] = get_analyzer


async def _with_session(fn: Callable[[AsyncSession], Any]) -> Any:
    engine = create_async_engine(get_settings().database_url)
    try:
        async with async_sessionmaker(engine, expire_on_commit=False)() as db:
            return await fn(db)
    finally:
        await engine.dispose()


async def _analyse(db: AsyncSession, analysis_id: uuid.UUID) -> dict[str, Any]:
    a = await db.get(MealAnalysis, analysis_id)
    if a is None or a.status != "queued":
        return {"skipped": True}
    meal = await db.get(Meal, a.meal_id)
    a.status = "running"
    await db.commit()

    analyzer = ANALYZER_FACTORY()
    if analyzer is None:
        result = AnalyzerResult("not_configured", "none", "none", message="Photo analysis is switched off.")
    elif meal is None or not meal.photo_key:
        result = AnalyzerResult("error", analyzer.name, analyzer.model_id, message="The photo is no longer stored.")
    else:
        jpeg = await asyncio.to_thread(StorageService().get_bytes, meal.photo_key)
        result = await asyncio.to_thread(analyzer.analyze, jpeg, float(get_settings().analysis_timeout_s))

    a.analyzer, a.model_id, a.model_version = result.analyzer, result.model_id, result.model_version
    a.prompt_version, a.raw_reply, a.latency_ms = PROMPT_VERSION, result.raw_reply or None, result.latency_ms
    a.usage, a.dish = result.usage or None, result.dish
    if result.outcome == "ok":
        a.candidates = await map_predictions(db, get_kg(), result.predictions)
        a.status, a.reason, a.message = "done", None, None
    else:
        # every failure ends UNRESOLVED with a reason, and the app offers manual entry (SI01)
        a.status, a.reason, a.message, a.candidates = "unresolved", result.outcome, result.message, []
    a.finished_at = datetime.now(UTC)
    await db.commit()
    # ids and numbers only: no photo, no food names, no personal data in logs
    log.info(
        "analysis finished",
        extra={"analysis_id": str(a.analysis_id), "status": a.status, "reason": a.reason,
               "analyzer": a.analyzer, "latency_ms": a.latency_ms},
    )  # fmt: skip
    return {"status": a.status, "reason": a.reason}


def run_analysis(analysis_id: str) -> dict[str, Any]:
    """RQ entry point: app.analyzer.job.run_analysis."""
    result: dict[str, Any] = asyncio.run(_with_session(lambda db: _analyse(db, uuid.UUID(analysis_id))))
    return result


async def _cleanup(db: AsyncSession, meal_id: uuid.UUID | None, older_than: timedelta) -> int:
    """Delete the photos of drafts never confirmed. The draft row stays, marked deleted (nothing silently vanishes)."""
    q = select(Meal).where(
        Meal.confirmation_status == "draft",
        Meal.deleted_at.is_(None),
        Meal.created_at < datetime.now(UTC) - older_than,
    )
    if meal_id is not None:
        q = q.where(Meal.meal_id == meal_id)
    storage = StorageService()
    count = 0
    for meal in (await db.scalars(q)).all():
        if meal.photo_key:
            await asyncio.to_thread(storage.delete, meal.photo_key)
        meal.photo_key, meal.deleted_at = None, datetime.now(UTC)
        count += 1
    await db.commit()
    return count


def cleanup_draft(meal_id: str) -> int:
    """Scheduled DRAFT_PHOTO_HOURS after a draft is created: removes its photo if it was never confirmed."""
    hours = timedelta(hours=get_settings().draft_photo_hours) - timedelta(minutes=1)
    count: int = asyncio.run(_with_session(lambda db: _cleanup(db, uuid.UUID(meal_id), hours)))
    return count


def cleanup_drafts() -> int:
    """Sweep for every old draft (in case a scheduled cleanup was lost)."""
    hours = timedelta(hours=get_settings().draft_photo_hours)
    count: int = asyncio.run(_with_session(lambda db: _cleanup(db, None, hours)))
    return count


if __name__ == "__main__":
    if sys.argv[1:] == ["cleanup"]:
        print(f"{cleanup_drafts()} abandoned draft photo(s) deleted")
    else:
        print(__doc__)
