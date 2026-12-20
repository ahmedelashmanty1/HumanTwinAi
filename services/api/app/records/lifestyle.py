"""What a day's records add up to, and the lifestyle section the twin keeps (FR12, FR14, FR16).

A kind with no record is absent, which means unknown. Estimated energy stays under its own key.
"""

import uuid
from collections import defaultdict
from collections.abc import Mapping, Sequence
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import DailyRecord

LIFESTYLE_DAYS = 7  # the twin keeps the most recent 7 days that have records


def current_records(user_id: uuid.UUID) -> Select[DailyRecord]:
    """Records that count: not corrected, not deleted, and not the calculated energy estimates."""
    return select(DailyRecord).where(
        DailyRecord.user_id == user_id,
        DailyRecord.replaced_by.is_(None),
        DailyRecord.deleted_at.is_(None),
        DailyRecord.confirmation_status == "confirmed",
        DailyRecord.record_type != "energy_expenditure",
    )


async def estimates_of(db: AsyncSession, records: Sequence[DailyRecord]) -> dict[uuid.UUID, DailyRecord]:
    """Exercise record -> its energy estimate, where one could be made."""
    ids = [r.record_id for r in records if r.record_type == "exercise"]
    if not ids:
        return {}
    rows = await db.scalars(select(DailyRecord).where(DailyRecord.parent_id.in_(ids)))
    return {r.parent_id: r for r in rows.all() if r.parent_id}


def _n(value: Decimal | None) -> str | None:
    return None if value is None else format(value.normalize(), "f")


def summarise_day(records: Sequence[DailyRecord], energy: Mapping[uuid.UUID, DailyRecord]) -> dict[str, Any]:
    by: dict[str, list[DailyRecord]] = defaultdict(list)
    for r in sorted(records, key=lambda r: (r.event_time, r.entry_time)):
        by[r.record_type].append(r)
    out: dict[str, Any] = {}
    if by["activity"]:
        out["activity_level"] = by["activity"][-1].label
    if by["steps"]:
        out["steps"] = _n(by["steps"][-1].value)
    if by["exercise"]:
        timed = [r.value for r in by["exercise"] if r.value is not None]
        if timed:
            out["exercise_min"] = _n(sum(timed, Decimal(0)))
        if len(timed) < len(by["exercise"]):
            out["exercise_min_complete"] = False  # a distance without a time: the minutes are at least this
        km = [Decimal(str(d)) for r in by["exercise"] if (d := (r.detail or {}).get("distance_km")) is not None]
        if km:
            out["exercise_km"] = _n(sum(km, Decimal(0)))
        out["exercises"] = sorted({r.label or "" for r in by["exercise"]})
        known = [energy[r.record_id].value or Decimal(0) for r in by["exercise"] if r.record_id in energy]
        out["estimated"] = {
            "exercise_kcal": _n(sum(known, Decimal(0))) if known else None,
            "complete": len(known) == len(by["exercise"]),
        }
    if by["sleep"]:
        out["sleep_min"] = _n(sum((r.value or Decimal(0) for r in by["sleep"]), Decimal(0)))
    for kind in ("stress", "energy"):
        if by[kind]:
            out[kind] = _n(by[kind][-1].value)  # the last one of the day
    if by["symptom"]:
        out["symptoms"] = [{"name": r.label, "severity": _n(r.value)} for r in by["symptom"]]
    if by["routine"]:
        out["routines"] = sorted({r.label or "" for r in by["routine"]})
    return out


async def recent_lifestyle(db: AsyncSession, user_id: uuid.UUID) -> dict[str, Any]:
    """The twin's lifestyle section. Weight is not here: it has its own place under the person."""
    mine = current_records(user_id).where(DailyRecord.record_type != "weight", DailyRecord.local_date.is_not(None))
    dates = (
        await db.scalars(
            select(DailyRecord.local_date)
            .where(mine.whereclause)  # type: ignore[arg-type]
            .distinct()
            .order_by(DailyRecord.local_date.desc())
            .limit(LIFESTYLE_DAYS)
        )
    ).all()
    days: dict[date, list[DailyRecord]] = defaultdict(list)
    if dates:
        for r in (await db.scalars(mine.where(DailyRecord.local_date.in_(dates)))).all():
            if r.local_date is not None:
                days[r.local_date].append(r)
    energy = await estimates_of(db, [r for rows in days.values() for r in rows])
    return {
        "window_days": LIFESTYLE_DAYS,
        "days": {d.isoformat(): summarise_day(days[d], energy) for d in sorted(days, reverse=True)},
    }
