"""Progress (UC21, FR11, FR35): what was recorded, day by day, beside references that name their source.

A day without a record is unknown, not zero. Averages say how many days they rest on. A target appears only when it
comes from the Dietary Reference Intakes or from the user's own goal.
"""

import uuid
from collections import defaultdict
from datetime import date, datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.auth.deps import DB, Me
from app.common.errors import ErrorBody
from app.db.models import DailyRecord, Feedback, Meal, Recommendation
from app.nutrition.calculator import Item, summary
from app.nutrition.intake import current_meals, day_totals
from app.nutrition.nutrients import CORE
from app.nutrition.schemas import TotalsOut
from app.records.daily import day_range
from app.records.lifestyle import current_records, estimates_of, summarise_day
from app.safety.checks import energy_need
from app.safety.dri import age_on, get_dri
from app.twin.service import build_snapshot

router = APIRouter(prefix="/api/v1/progress", tags=["progress"])
ERRORS: dict[int | str, dict[str, Any]] = {401: {"model": ErrorBody}, 422: {"model": ErrorBody}}
LEVEL = {"inactive": "inactive", "low_active": "low active", "active": "active", "very_active": "very active"}


class DayProgressOut(BaseModel):
    date: date
    meals: int
    nutrition: TotalsOut | None = Field(description="Null when no meal is logged: unknown, not zero")
    steps: float | None
    activity_level: str | None
    exercise_min: float | None
    exercise_min_complete: bool = Field(description="False when an exercise has a distance but no time")
    exercise_km: float | None = Field(description="Distances that were given")
    exercise_kcal_estimated: float | None = Field(description="Estimate, kept apart from what was observed")
    exercise_kcal_complete: bool = Field(description="False when an exercise of the day could not be estimated")
    sleep_min: float | None
    stress: float | None
    energy: float | None


class AverageOut(BaseModel):
    key: str
    label: str
    unit: str
    average: float | None
    days_counted: int = Field(description="Days with a complete value")
    days_left_out: int = Field(description="Days with meals whose total is incomplete, so not averaged")


class WeightPointOut(BaseModel):
    record_id: uuid.UUID
    measured_at: datetime
    local_date: date
    value_kg: float


class TargetSourceOut(BaseModel):
    name: str
    url: str | None = Field(description="Null for the user's own goal")


class TargetOut(BaseModel):
    key: str
    label: str
    lower: float | None
    upper: float | None
    unit: str
    note: str
    source: TargetSourceOut


class CountsOut(BaseModel):
    released: int = Field(description="Requests that ended with a meal, including the ones now outdated")
    outdated: int
    withheld: int
    needs_information: int
    incomplete: int


class AdherenceOut(BaseModel):
    followed: int
    partly: int
    declined: int
    unanswered: int = Field(description="No answer: unknown, never counted as followed")


class ProgressOut(BaseModel):
    start: date
    end: date
    days: list[DayProgressOut] = Field(description="Every day of the period, oldest first")
    days_with_meals: int
    nutrition_total: TotalsOut | None
    averages: list[AverageOut]
    weights: list[WeightPointOut]
    targets: list[TargetOut]
    targets_missing: str | None = Field(description="Why some references are not shown")
    recommendations: CountsOut
    adherence: AdherenceOut


AVERAGED = ("energy_kcal", "protein", "fibre", "sodium")


def _averages(per_day: dict[date, tuple[int, list[Item]]], life: dict[date, dict[str, Any]]) -> list[AverageOut]:
    out = []
    totals = {d: summary(items, CORE) for d, (_, items) in per_day.items()}
    for key in AVERAGED:
        rows = [n for t in totals.values() for n in TotalsOut.model_validate(t).nutrients if n.key == key]
        known = [n.value for n in rows if n.complete and n.value is not None]
        if rows:
            out.append(
                AverageOut(
                    key=key, label=rows[0].label, unit=rows[0].unit, days_counted=len(known),
                    average=round(sum(known) / len(known), 1) if known else None, days_left_out=len(rows) - len(known),
                )
            )  # fmt: skip
    for key, label, unit in (
        ("sleep_min", "Sleep", "min"),
        ("steps", "Steps", "steps"),
        ("exercise_min", "Exercise", "min"),
    ):
        rows_of = [day for day in life.values() if day.get(key) is not None]
        known = [float(day[key]) for day in rows_of if day.get(f"{key}_complete", True)]
        if known:
            out.append(
                AverageOut(key=key, label=label, unit=unit, average=round(sum(known) / len(known), 1),
                           days_counted=len(known), days_left_out=len(rows_of) - len(known))
            )  # fmt: skip
    return out


def _targets(snapshot: dict[str, Any], day: date) -> tuple[list[TargetOut], str | None]:
    dri, person = get_dri(), snapshot["person"]
    age, sex = age_on(person["date_of_birth"], day), person["sex"]
    out = []
    for key, kind, label, note in (
        ("sodium", "CDRR", "Sodium", "Daily level above which lowering intake reduces the risk of chronic disease."),
        ("fibre", "AI", "Fibre", "Adequate Intake per day."),
        ("protein", "RDA", "Protein", "Recommended Dietary Allowance per day."),
    ):
        ref = dri.find(key, kind, age, sex)
        if ref is not None:
            out.append(
                TargetOut(key=key, label=label, lower=ref.lower, upper=ref.upper, unit=ref.unit, note=note,
                          source=TargetSourceOut(**ref.source()))
            )  # fmt: skip
    need = energy_need(snapshot, day, dri)
    if need is not None:
        low, high, source, level = need
        basis = f"for the activity level you recorded ({LEVEL[level]})" if level else "from inactive to very active"
        out.append(
            TargetOut(
                key="energy_kcal", label="Energy", lower=round(low), upper=round(high), unit="kcal",
                note=f"Estimated need per day to keep your current weight, {basis}. It is an estimate.",
                source=TargetSourceOut(**source),
            )
        )  # fmt: skip
    for goal in snapshot["goals"]:
        if goal["target_value"] is not None and goal["target_unit"] == "kg":
            by = f" by {goal['target_date']}" if goal["target_date"] else ""
            value = float(goal["target_value"])
            out.append(
                TargetOut(
                    key="weight_kg", label="Weight", lower=value, upper=value, unit="kg", note=f"Your target{by}.",
                    source=TargetSourceOut(name=f"Your goal, set on {goal['effective_date']}", url=None),
                )
            )  # fmt: skip
    missing = None
    if age is None:
        missing = "Add your date of birth to see daily reference values."
    elif need is None:
        missing = (
            "The energy equations on file are for adults of 19 and over."
            if age < 19
            else "Add your height and weight to see your estimated energy need."
        )
    return out, missing


@router.get("", response_model=ProgressOut, responses=ERRORS)
async def progress(
    me: Me, db: DB, start: Annotated[date | None, Query()] = None, end: Annotated[date | None, Query()] = None
) -> ProgressOut:
    """A period of the user's own days (the last 7 by default)."""
    start, end = day_range(start, end)
    meals = (await db.scalars(current_meals(me.user_id).where(Meal.local_date >= start, Meal.local_date <= end))).all()
    per_day = await day_totals(db, meals)
    records = (
        await db.scalars(
            current_records(me.user_id).where(DailyRecord.local_date >= start, DailyRecord.local_date <= end)
        )
    ).all()
    by_day: dict[date, list[DailyRecord]] = defaultdict(list)
    for r in records:
        if r.local_date is not None:
            by_day[r.local_date].append(r)
    energy = await estimates_of(db, records)
    life = {d: summarise_day(rows, energy) for d, rows in by_day.items()}

    days = []
    for n in range((end - start).days + 1):
        d = start + timedelta(days=n)
        count, items = per_day.get(d, (0, []))
        day = life.get(d, {})
        est = day.get("estimated", {})
        days.append(
            DayProgressOut(
                date=d, meals=count, nutrition=TotalsOut.model_validate(summary(items, CORE)) if count else None,
                steps=day.get("steps"), activity_level=day.get("activity_level"), exercise_min=day.get("exercise_min"),
                exercise_min_complete=day.get("exercise_min_complete", True), exercise_km=day.get("exercise_km"),
                exercise_kcal_estimated=est.get("exercise_kcal"), exercise_kcal_complete=est.get("complete", True),
                sleep_min=day.get("sleep_min"), stress=day.get("stress"), energy=day.get("energy"),
            )
        )  # fmt: skip

    # Suggestions belong to the day they were asked for, which the request stored.
    day_asked = Recommendation.model_config_used["request"]["local_date"].astext
    asked = (
        Recommendation.user_id == me.user_id, day_asked >= start.isoformat(), day_asked <= end.isoformat(),
    )  # fmt: skip
    by_status = select(Recommendation.status, func.count()).where(*asked).group_by(Recommendation.status)
    status: dict[str, int] = {name: n for name, n in (await db.execute(by_status)).all()}
    by_answer = (
        select(Feedback.adherence_status, func.count())
        .join(Recommendation, Recommendation.recommendation_id == Feedback.recommendation_id)
        .where(*asked, Feedback.replaced_by.is_(None))
        .group_by(Feedback.adherence_status)
    )
    answers: dict[str, int] = {name: n for name, n in (await db.execute(by_answer)).all()}
    shown = status.get("RELEASED", 0) + status.get("OUTDATED", 0)
    targets, missing = _targets(await build_snapshot(db, me.user_id), end)
    all_items = [i for _, items in per_day.values() for i in items]
    return ProgressOut(
        start=start, end=end, days=days, days_with_meals=len(per_day),
        nutrition_total=TotalsOut.model_validate(summary(all_items, CORE)) if per_day else None,
        averages=_averages(per_day, life),
        weights=[
            WeightPointOut(record_id=r.record_id, measured_at=r.event_time, local_date=r.local_date, value_kg=r.value)
            for r in sorted(records, key=lambda r: (r.event_time, r.entry_time))
            if r.record_type == "weight"
        ],
        targets=targets, targets_missing=missing,
        recommendations=CountsOut(
            released=shown, outdated=status.get("OUTDATED", 0), withheld=status.get("WITHHELD", 0),
            needs_information=status.get("NEEDS_INFORMATION", 0), incomplete=status.get("INCOMPLETE", 0),
        ),
        adherence=AdherenceOut(
            followed=answers.get("followed", 0), partly=answers.get("partly", 0), declined=answers.get("declined", 0),
            unanswered=shown - sum(answers.values()),
        ),
    )  # fmt: skip
