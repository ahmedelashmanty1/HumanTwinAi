"""Import from the phone's health app (FR38): Health Connect on Android, Apple Health on iPhone.

The app reads on the phone, with the user's permission, and sends only steps, sleep, exercise and weight. Each record
keeps where it came from, its time and its unit. The same event counts once: a sample seen before is skipped or, if the
phone's value changed, corrected with its history. What the user typed, corrected or deleted always wins.
"""

import uuid
from collections import defaultdict
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import DB, Me
from app.common.errors import ApiError, ErrorBody
from app.common.idempotency import require_idempotency_key, run_once
from app.db.models import DailyRecord, User
from app.records.daily import ExerciseIn, SleepIn, StepsIn, WeightIn, insert, row_from, same_day, same_record
from app.records.lifestyle import current_records
from app.twin.service import Source, record_change

router = APIRouter(prefix="/api/v1/health-import", tags=["health import"])
ERRORS: dict[int | str, dict[str, Any]] = {c: {"model": ErrorBody} for c in (400, 401, 409, 422)}
MAX_SAMPLES = 500


class SampleIn(BaseModel):
    external_id: str = Field(min_length=1, max_length=200, description="The phone's own ID of this record")
    origin: str | None = Field(default=None, max_length=100, description="The app or device that recorded it")
    record: Annotated[StepsIn | ExerciseIn | SleepIn | WeightIn, Field(discriminator="record_type")]


class ImportIn(BaseModel):
    platform: Literal["health_connect", "apple_health"]
    samples: list[SampleIn] = Field(max_length=MAX_SAMPLES)


class ImportOut(BaseModel):
    twin_version: int | None = Field(description="One new version for the whole import, or null if nothing changed")
    added: int
    updated: int = Field(description="Records whose value changed on the phone; the earlier value is kept")
    unchanged: int
    kept_yours: int = Field(description="Left out because you typed, corrected or deleted that record")


async def _yours_already(db: AsyncSession, row: DailyRecord) -> bool:
    """Whether the user's own entry already covers this event, without times that could show the overlap."""
    mine = current_records(row.user_id).where(
        DailyRecord.record_type == row.record_type, DailyRecord.local_date == row.local_date
    )
    if row.record_type == "steps":
        return await same_day(db, row) is not None
    if row.record_type == "exercise":
        rows = (await db.scalars(mine.where(DailyRecord.end_time.is_(None)))).all()
        key = (row.detail or {}).get("exercise")
        return any((r.detail or {}).get("exercise") == key for r in rows)
    if row.record_type == "weight":
        return any(r.value == row.value for r in (await db.scalars(mine)).all())
    return False


async def _import(db: AsyncSession, user_id: uuid.UUID, body: ImportIn) -> tuple[ImportOut, list[Source]]:
    await db.execute(select(User.user_id).where(User.user_id == user_id).with_for_update())
    out, sources = ImportOut(twin_version=None, added=0, updated=0, unchanged=0, kept_yours=0), []
    samples = {s.external_id: s for s in body.samples}  # a sample sent twice in one request counts once
    seen: dict[str, list[DailyRecord]] = defaultdict(list)
    query = select(DailyRecord).where(
        DailyRecord.user_id == user_id, DailyRecord.source == body.platform, DailyRecord.external_id.in_(samples)
    )
    for r in (await db.scalars(query)).all():
        seen[r.external_id or ""].append(r)
    # weights first, so an exercise of the same import is estimated with them
    for s in sorted(samples.values(), key=lambda s: s.record.record_type != "weight"):
        row = row_from(user_id, s.record)
        row.source = body.platform
        row.detail = (row.detail or {}) | ({"origin": s.origin} if s.origin else {})
        old = next((r for r in seen[s.external_id] if r.replaced_by is None), None)
        if seen[s.external_id] and (old is None or old.deleted_at is not None):
            out.kept_yours += 1  # corrected or deleted by the user: the phone does not bring it back
            continue
        if old is not None and (same_record(old, row) or row.record_type == "steps" and old.value == row.value):
            out.unchanged += 1
            continue
        if old is None and await _yours_already(db, row):
            out.kept_yours += 1
            continue
        try:
            await insert(db, row, old)
        except ApiError as exc:
            if exc.code != "overlapping_record":
                raise
            out.kept_yours += 1
            continue
        row.external_id = s.external_id  # after the earlier version is marked replaced: one current row per id
        await db.flush()
        sources += [Source("daily_record", r.record_id) for r in (old, row) if r is not None]
        if old is None:
            out.added += 1
        else:
            out.updated += 1
    return out, sources


@router.post("", response_model=ImportOut, responses=ERRORS)
async def import_samples(body: ImportIn, me: Me, db: DB, key: str = Depends(require_idempotency_key)) -> ImportOut:
    """Save what the phone's health app holds. Sending the same records again changes nothing."""

    async def work() -> ImportOut:
        out, sources = await _import(db, me.user_id, body)
        if sources:
            state = await record_change(db, me.user_id, "Imported from your phone", sources, force=True)
            out.twin_version = state.version if state else None
        return out

    return await run_once(
        db, user_id=me.user_id, endpoint="POST /health-import", key=key,
        payload=body.model_dump(mode="json"), model=ImportOut, work=work,
    )  # fmt: skip
