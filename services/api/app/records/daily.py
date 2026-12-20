"""Daily records (UC11, FR12, FR14, FR15): activity, steps, exercise, sleep, stress, energy, symptoms, routines, weight.

Every record keeps its own date, unit and basis. A correction makes a new record and keeps the old one. Anything the
user does not enter stays unknown. Activity level and steps are one value per day; a second one corrects the first.
"""

import uuid
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Any, Literal, Self

from fastapi import APIRouter, Depends, Query
from pydantic import AwareDatetime, BaseModel, Field, StringConstraints, model_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import DB, Me
from app.common.errors import ApiError, ErrorBody
from app.common.idempotency import require_idempotency_key, run_once
from app.db.models import DailyRecord, User
from app.records.lifestyle import current_records, estimates_of
from app.records.met import Activity, estimate, get_activities
from app.twin.service import Source, latest_weight, record_change

router = APIRouter(prefix="/api/v1/daily-records", tags=["daily records"])
ERRORS: dict[int | str, dict[str, Any]] = {c: {"model": ErrorBody} for c in (400, 401, 404, 409, 422)}

CLOCK_SKEW = timedelta(minutes=10)
MAX_SLEEP = timedelta(hours=24)
MAX_RANGE_DAYS = 92
SCALE = "0-10, reported by you"
PER_DAY = ("activity", "steps")
IMPORTED = {"health_connect": "Health Connect", "apple_health": "Apple Health"}  # FR38
ACTIVITY_LABEL = {
    "inactive": "Inactive",
    "low_active": "Low active",
    "active": "Active",
    "very_active": "Very active",
}

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Score = Annotated[int, Field(ge=0, le=10, description="0 (none) to 10 (highest), as the user feels it")]
ActivityLevel = Literal["inactive", "low_active", "active", "very_active"]
RecordType = Literal[
    "activity", "steps", "exercise", "energy_expenditure", "sleep", "stress", "energy", "symptom", "routine", "weight"
]


class _At(BaseModel):
    at: AwareDatetime = Field(description="When, with the phone's UTC offset; its date is the day it counts on")

    @model_validator(mode="after")
    def _not_future(self) -> Self:
        if self.at > datetime.now(UTC) + CLOCK_SKEW:
            raise ValueError("The time is in the future.")
        return self


class ActivityIn(_At):
    record_type: Literal["activity"]
    level: ActivityLevel


class StepsIn(_At):
    record_type: Literal["steps"]
    steps: int = Field(ge=0, le=200_000, description="The day's total so far")


class ExerciseIn(_At):
    """`at` is the start when `time_known`, otherwise only its day counts."""

    record_type: Literal["exercise"]
    exercise: str = Field(max_length=40, description="A key from /daily-records/exercises, or 'other' with a name")
    name: Name | None = None
    minutes: int | None = Field(default=None, ge=1, le=1440, description="Null when only the distance is known")
    distance_km: Decimal | None = Field(default=None, gt=0, le=500, max_digits=6, decimal_places=3)
    time_known: bool = True

    @model_validator(mode="after")
    def _known(self) -> Self:
        if self.exercise == "other":
            if self.name is None:
                raise ValueError("Give the exercise a name.")
        elif self.exercise not in get_activities():
            raise ValueError("Choose an exercise from the list, or 'other' with a name.")
        if self.minutes is None and self.distance_km is None:
            raise ValueError("Give how long or how far.")
        if self.time_known and self.at + timedelta(minutes=self.minutes or 0) > datetime.now(UTC) + CLOCK_SKEW:
            raise ValueError("This exercise would end in the future. Check the start time.")
        return self


class SleepIn(BaseModel):
    """A start and an end, or only how long. A night counts on the day the user woke up."""

    record_type: Literal["sleep"]
    start: AwareDatetime | None = None
    end: AwareDatetime | None = None
    minutes: int | None = Field(default=None, ge=1, le=1440)
    at: AwareDatetime | None = Field(default=None, description="With `minutes`: any time on the wake-up day")

    @model_validator(mode="after")
    def _one_way(self) -> Self:
        limit = datetime.now(UTC) + CLOCK_SKEW
        if self.minutes is not None:
            if self.start is not None or self.end is not None:
                raise ValueError("Give the two times or the duration, not both.")
            if self.at is None:
                raise ValueError("Give the wake-up day.")
            if self.at > limit:
                raise ValueError("The time is in the future.")
            return self
        if self.start is None or self.end is None:
            raise ValueError("Give when you fell asleep and when you woke up, or how long you slept.")
        if self.end <= self.start:
            raise ValueError("The wake-up time must be after the time you fell asleep.")
        if self.end - self.start > MAX_SLEEP:
            raise ValueError("One sleep cannot be longer than 24 hours. Check the dates.")
        if self.end > limit:
            raise ValueError("The wake-up time is in the future.")
        return self


class StressIn(_At):
    record_type: Literal["stress"]
    score: Score


class EnergyIn(_At):
    record_type: Literal["energy"]
    score: Score


class SymptomIn(_At):
    record_type: Literal["symptom"]
    name: Name
    severity: Score | None = Field(default=None, description="Left out = unknown")


class RoutineIn(_At):
    record_type: Literal["routine"]
    name: Name = Field(description="A habit or routine of the day, for example 'fasting' or 'night shift'")


class WeightIn(_At):
    record_type: Literal["weight"]
    weight_kg: Decimal = Field(ge=20, le=400, max_digits=5, decimal_places=2)


RecordIn = Annotated[
    ActivityIn | StepsIn | ExerciseIn | SleepIn | StressIn | EnergyIn | SymptomIn | RoutineIn | WeightIn,
    Field(discriminator="record_type"),
]


class RecordsIn(BaseModel):
    records: list[RecordIn] = Field(min_length=1, max_length=10)


class RecordSourceOut(BaseModel):
    name: str
    url: str


class EstimateOut(BaseModel):
    kcal: float | None = Field(description="Null when it cannot be estimated; `method` says why")
    method: str
    source: RecordSourceOut | None


class RecordOut(BaseModel):
    record_id: uuid.UUID
    record_type: RecordType
    label: str | None = Field(description="Exercise, symptom or routine name; activity level key")
    value: float | None
    unit: str | None = Field(description="steps, min, kg or the 0-10 scale")
    event_time: datetime
    end_time: datetime | None
    local_date: date
    time_known: bool
    entry_time: datetime
    basis: str = Field(description="How the value is known, for example 'Entered by you'")
    status: Literal["current", "replaced", "deleted"]
    exercise: str | None = Field(description="The exercise key, for editing")
    distance_km: float | None = Field(description="Exercise only, when it was given")
    estimate: EstimateOut | None = Field(description="Exercise only: energy, estimated and kept apart")


class RecordDetailOut(RecordOut):
    history: list[RecordOut] = Field(description="Earlier and later versions of this record, newest first")


class RecordsSavedOut(BaseModel):
    twin_version: int | None = Field(description="One new version for the whole request, or null if nothing changed")
    records: list[RecordOut]


class RecordDeletedOut(BaseModel):
    twin_version: int | None
    record_id: uuid.UUID


class ExerciseOut(BaseModel):
    key: str
    label: str
    met: float
    description: str
    source: RecordSourceOut


# ---- reading --------------------------------------------------------------------------------------------------


def _basis(r: DailyRecord) -> str:
    detail = r.detail or {}
    if r.source in IMPORTED:
        return f"From {IMPORTED[r.source]}" + (f" ({detail['origin']})" if detail.get("origin") else "")
    if r.record_type == "sleep" and not detail.get("time_known", True):
        return "Duration entered by you; times not given"
    return "Entered by you"


def _out(r: DailyRecord, energy: DailyRecord | None) -> RecordOut:
    detail = r.detail or {}
    est = None
    if r.record_type == "exercise":
        if energy is not None:
            est = EstimateOut(
                kcal=float(energy.value or 0), method=energy.estimation_method or "",
                source=RecordSourceOut(**(energy.detail or {})["source"]),
            )  # fmt: skip
        else:
            est = EstimateOut(kcal=None, method=detail.get("no_estimate", "Energy not estimated."), source=None)
    return RecordOut(
        record_id=r.record_id,
        record_type=r.record_type,
        label=r.label,
        value=None if r.value is None else float(r.value),
        unit=r.unit,
        event_time=r.event_time,
        end_time=r.end_time,
        local_date=r.local_date or r.event_time.date(),
        time_known=bool(detail.get("time_known", True)),
        entry_time=r.entry_time,
        basis=_basis(r),
        status="deleted" if r.deleted_at else "replaced" if r.replaced_by else "current",
        exercise=detail.get("exercise"),
        distance_km=detail.get("distance_km"),
        estimate=est,
    )


async def _outs(db: AsyncSession, records: Sequence[DailyRecord]) -> list[RecordOut]:
    energy = await estimates_of(db, records)
    return [_out(r, energy.get(r.record_id)) for r in records]


# ---- writing --------------------------------------------------------------------------------------------------


def row_from(user_id: uuid.UUID, body: Any) -> DailyRecord:
    """One validated input as a record. Nothing here guesses a missing value."""
    row = DailyRecord(
        record_id=uuid.uuid4(), user_id=user_id, record_type=body.record_type, entry_time=datetime.now(UTC),
        source="manual", confirmation_status="confirmed", is_estimated=False,
    )  # fmt: skip
    if isinstance(body, SleepIn):
        if body.start is not None and body.end is not None:
            row.event_time, row.end_time, row.local_date = body.start, body.end, body.end.date()
            row.value, row.detail = Decimal(round((body.end - body.start).total_seconds() / 60)), {"time_known": True}
        else:
            assert body.at is not None and body.minutes is not None
            row.event_time, row.local_date = body.at, body.at.date()
            row.value, row.detail = Decimal(body.minutes), {"time_known": False}
        row.unit = "min"
        return row
    row.event_time, row.local_date = body.at, body.at.date()
    if isinstance(body, ActivityIn):
        row.label = body.level
    elif isinstance(body, StepsIn):
        row.value, row.unit = Decimal(body.steps), "steps"
    elif isinstance(body, ExerciseIn):
        known = get_activities().get(body.exercise)
        row.label = known.label if known else body.name
        row.unit = "min"
        row.value = None if body.minutes is None else Decimal(body.minutes)
        row.detail = {"exercise": body.exercise, "time_known": body.time_known}
        if body.distance_km is not None:
            row.detail["distance_km"] = float(body.distance_km)
        if body.time_known and body.minutes is not None:
            row.end_time = body.at + timedelta(minutes=body.minutes)
    elif isinstance(body, StressIn | EnergyIn):
        row.value, row.unit = Decimal(body.score), SCALE
    elif isinstance(body, SymptomIn):
        row.label = body.name
        if body.severity is not None:
            row.value, row.unit = Decimal(body.severity), SCALE
    elif isinstance(body, RoutineIn):
        row.label = body.name
    elif isinstance(body, WeightIn):
        row.value, row.unit = body.weight_kg, "kg"
    return row


_SAME = ("record_type", "label", "value", "unit", "event_time", "end_time", "local_date")


def same_record(a: DailyRecord, b: DailyRecord) -> bool:
    x, y = a.detail or {}, b.detail or {}
    return all(getattr(a, f) == getattr(b, f) for f in _SAME) and all(
        x.get(k) == y.get(k) for k in ("time_known", "distance_km")
    )


async def _check_overlap(db: AsyncSession, row: DailyRecord, replacing: uuid.UUID | None) -> None:
    """One event counts once: overlapping sleep or overlapping timed exercise is refused, never added up."""
    if row.record_type not in ("sleep", "exercise"):
        return
    query = current_records(row.user_id).where(DailyRecord.record_type == row.record_type)
    if replacing is not None:
        query = query.where(DailyRecord.record_id != replacing)
    if row.end_time is not None:
        hit = await db.scalar(
            query.where(
                DailyRecord.end_time.is_not(None),
                DailyRecord.event_time < row.end_time,
                DailyRecord.end_time > row.event_time,
            ).limit(1)
        )
        if hit is not None:
            what = "sleep" if row.record_type == "sleep" else "exercise"
            raise ApiError(
                409, "overlapping_record", f"This overlaps {what} you already logged. Edit that record instead."
            )
    if row.record_type == "sleep":
        same_day = (await db.scalars(query.where(DailyRecord.local_date == row.local_date))).all()
        if same_day and (row.end_time is None or any(r.end_time is None for r in same_day)):
            raise ApiError(
                409, "overlapping_record",
                "Sleep is already logged for that day. Without both times it could count twice, so edit it instead.",
            )  # fmt: skip


async def _add_estimate(db: AsyncSession, row: DailyRecord) -> DailyRecord | None:
    """The energy estimate of an exercise as its own record, marked as an estimate with its method (FR12)."""
    if row.record_type != "exercise":
        return None
    user = await db.get(User, row.user_id)
    weight = await weight_on(db, row.user_id, row.local_date or row.event_time.date())
    detail = dict(row.detail or {})
    if row.value is None:
        row.detail = detail | {"no_estimate": "Energy not estimated: how long it took is not recorded."}
        return None
    est = estimate(
        detail["exercise"], float(row.value), float(weight.value) if weight and weight.value else None,
        user.date_of_birth if user else None, row.local_date or row.event_time.date(),
    )  # fmt: skip
    if est.kcal is None:
        row.detail = detail | {"no_estimate": est.method}
        return None
    energy = DailyRecord(
        record_id=uuid.uuid4(), user_id=row.user_id, record_type="energy_expenditure", value=Decimal(str(est.kcal)),
        unit="kcal", event_time=row.event_time, end_time=row.end_time, local_date=row.local_date,
        entry_time=row.entry_time, source="calculation", confirmation_status="confirmed", is_estimated=True,
        estimation_method=est.method, parent_id=row.record_id,
        detail={"source": est.source, "weight_record_id": str(weight.record_id) if weight else None},
    )  # fmt: skip
    db.add(energy)
    return energy


async def weight_on(db: AsyncSession, user_id: uuid.UUID, day: date) -> DailyRecord | None:
    """The last weight measured on or before that day, otherwise the latest one on record."""
    row: DailyRecord | None = await db.scalar(
        current_records(user_id)
        .where(DailyRecord.record_type == "weight", DailyRecord.local_date <= day)
        .order_by(DailyRecord.event_time.desc(), DailyRecord.entry_time.desc())
        .limit(1)
    )
    return row or await latest_weight(db, user_id)


async def same_day(db: AsyncSession, row: DailyRecord) -> DailyRecord | None:
    found: DailyRecord | None = await db.scalar(
        current_records(row.user_id)
        .where(DailyRecord.record_type == row.record_type, DailyRecord.local_date == row.local_date)
        .limit(1)
    )
    return found


async def save(db: AsyncSession, user_id: uuid.UUID, bodies: Sequence[Any]) -> tuple[list[DailyRecord], list[Source]]:
    """Add records without committing. Returns the current rows and the changed ones (empty: nothing changed)."""
    await db.execute(select(User.user_id).where(User.user_id == user_id).with_for_update())  # one writer per user
    rows, sources = [], []
    # weights first, so an exercise in the same request is estimated with the weight given beside it
    for body in sorted(bodies, key=lambda b: b.record_type != "weight"):
        row = row_from(user_id, body)
        old = await same_day(db, row) if row.record_type in PER_DAY else None
        if old is not None and (old.label, old.value) == (row.label, row.value):
            rows.append(old)
            continue
        rows.append(await insert(db, row, old))
        sources += [Source("daily_record", r.record_id) for r in (old, row) if r is not None]
    return rows, sources


async def insert(db: AsyncSession, row: DailyRecord, old: DailyRecord | None) -> DailyRecord:
    await _check_overlap(db, row, old.record_id if old else None)
    db.add(row)
    await db.flush()
    await _add_estimate(db, row)
    if old is not None:
        old.replaced_by = row.record_id
    await db.flush()
    return row


REASON = {
    "activity": "Activity level recorded", "steps": "Steps recorded", "exercise": "Exercise recorded",
    "sleep": "Sleep recorded", "stress": "Stress recorded", "energy": "Energy level recorded",
    "symptom": "Symptom recorded", "routine": "Routine recorded", "weight": "Weight recorded",
}  # fmt: skip


@router.get("/exercises", response_model=list[ExerciseOut], responses={401: {"model": ErrorBody}})
async def exercises(me: Me) -> list[ExerciseOut]:
    """Exercises with a published energy value. Any other exercise can be saved, without an estimate."""

    def out(a: Activity) -> ExerciseOut:
        return ExerciseOut(
            key=a.key, label=a.label, met=a.met, description=a.description, source=RecordSourceOut(**a.source)
        )

    return [out(a) for a in get_activities().values()]


@router.post("", status_code=201, response_model=RecordsSavedOut, responses=ERRORS)
async def add_records(body: RecordsIn, me: Me, db: DB, key: str = Depends(require_idempotency_key)) -> RecordsSavedOut:
    """Save one or more records. One request makes at most one twin version; a retry creates nothing."""

    async def work() -> RecordsSavedOut:
        rows, sources = await save(db, me.user_id, body.records)
        version = None
        if sources:
            kinds = {r.record_type for r in body.records}
            reason = REASON[kinds.pop()] if len(kinds) == 1 else "Daily records added"
            state = await record_change(db, me.user_id, reason, sources, force=True)
            version = state.version if state else None
        return RecordsSavedOut(twin_version=version, records=await _outs(db, rows))

    return await run_once(
        db, user_id=me.user_id, endpoint="POST /daily-records", key=key,
        payload=body.model_dump(mode="json"), model=RecordsSavedOut, work=work,
    )  # fmt: skip


def day_range(start: date | None, end: date | None, default_days: int = 7) -> tuple[date, date]:
    end = end or datetime.now(UTC).date()
    start = start or end - timedelta(days=default_days - 1)
    if start > end:
        raise ApiError(422, "validation_error", "The start date must not be after the end date.", "start")
    if (end - start).days >= MAX_RANGE_DAYS:
        raise ApiError(422, "validation_error", f"Choose at most {MAX_RANGE_DAYS} days.", "start")
    return start, end


@router.get("", response_model=list[RecordOut], responses=ERRORS)
async def list_records(
    me: Me, db: DB, start: Annotated[date | None, Query()] = None, end: Annotated[date | None, Query()] = None
) -> list[RecordOut]:
    """Current records of a period, newest first, by the user's own days."""
    start, end = day_range(start, end)
    rows = await db.scalars(
        current_records(me.user_id)
        .where(DailyRecord.local_date >= start, DailyRecord.local_date <= end)
        .order_by(DailyRecord.local_date.desc(), DailyRecord.event_time.desc())
    )
    return await _outs(db, rows.all())


async def _mine(db: AsyncSession, user_id: uuid.UUID, record_id: uuid.UUID) -> DailyRecord:
    row: DailyRecord | None = await db.scalar(
        select(DailyRecord).where(
            DailyRecord.record_id == record_id, DailyRecord.user_id == user_id,
            DailyRecord.record_type != "energy_expenditure",
        )
    )  # fmt: skip
    if row is None:
        raise ApiError(404, "not_found", "No record with this ID.")
    return row


@router.get("/{record_id}", response_model=RecordDetailOut, responses=ERRORS)
async def get_record(record_id: uuid.UUID, me: Me, db: DB) -> RecordDetailOut:
    """One record with every version of it. Corrected and deleted values stay readable."""
    row = await _mine(db, me.user_id, record_id)
    family = [row]
    while True:
        ids = [r.record_id for r in family]
        next_ids = [r.replaced_by for r in family if r.replaced_by]
        more = (
            await db.scalars(
                select(DailyRecord).where(
                    DailyRecord.user_id == me.user_id,
                    DailyRecord.record_id.not_in(ids),
                    DailyRecord.replaced_by.in_(ids) | DailyRecord.record_id.in_(next_ids),
                )
            )
        ).all()
        if not more:
            break
        family += more
    family.sort(key=lambda r: r.entry_time, reverse=True)
    outs = {o.record_id: o for o in await _outs(db, family)}
    return RecordDetailOut(**outs[row.record_id].model_dump(), history=list(outs.values()))


@router.put("/{record_id}", response_model=RecordsSavedOut, responses=ERRORS)
async def correct_record(
    record_id: uuid.UUID, body: RecordIn, me: Me, db: DB, key: str = Depends(require_idempotency_key)
) -> RecordsSavedOut:
    """Correct a record: a new one replaces it and the old one is kept. An energy estimate is made again."""

    async def work() -> RecordsSavedOut:
        await db.execute(select(User.user_id).where(User.user_id == me.user_id).with_for_update())
        old = await _mine(db, me.user_id, record_id)
        if old.deleted_at is not None:
            raise ApiError(409, "record_deleted", "This record was deleted.")
        if old.replaced_by is not None:
            raise ApiError(409, "already_replaced", "This record was already corrected. Edit the newest one.")
        if old.record_type != body.record_type:
            raise ApiError(422, "validation_error", "A correction keeps the kind of record.", "record_type")
        row = row_from(me.user_id, body)
        if same_record(old, row) and (old.detail or {}).get("exercise") == (row.detail or {}).get("exercise"):
            return RecordsSavedOut(twin_version=None, records=await _outs(db, [old]))
        if row.record_type in PER_DAY and row.local_date != old.local_date and await same_day(db, row):
            raise ApiError(409, "overlapping_record", "That day already has this record. Edit that one instead.")
        await insert(db, row, old)
        state = await record_change(
            db, me.user_id, f"{REASON[row.record_type].rsplit(' ', 1)[0]} corrected",
            [Source("daily_record", old.record_id), Source("daily_record", row.record_id)], force=True,
        )  # fmt: skip
        return RecordsSavedOut(twin_version=state.version if state else None, records=await _outs(db, [row]))

    return await run_once(
        db, user_id=me.user_id, endpoint=f"PUT /daily-records/{record_id}", key=key,
        payload=body.model_dump(mode="json"), model=RecordsSavedOut, work=work,
    )  # fmt: skip


@router.delete("/{record_id}", response_model=RecordDeletedOut, responses=ERRORS)
async def delete_record(record_id: uuid.UUID, me: Me, db: DB) -> RecordDeletedOut:
    """Delete a record. It is kept, marked deleted, and no longer counts. Deleting again changes nothing."""
    row = await _mine(db, me.user_id, record_id)
    if row.replaced_by is not None:
        raise ApiError(409, "already_replaced", "This record was corrected. Delete the newest version.")
    if row.deleted_at is not None:
        return RecordDeletedOut(twin_version=None, record_id=row.record_id)
    row.deleted_at = datetime.now(UTC)
    state = await record_change(
        db, me.user_id, f"{REASON[row.record_type].rsplit(' ', 1)[0]} deleted",
        [Source("daily_record", row.record_id)], force=True,
    )  # fmt: skip
    await db.commit()
    return RecordDeletedOut(twin_version=state.version if state else None, record_id=row.record_id)
