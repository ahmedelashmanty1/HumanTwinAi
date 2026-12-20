"""Recommendation requests (FR20-FR32, UI05): ask, read, another option, history."""

import asyncio
import logging
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import AwareDatetime, BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import DB, Me
from app.common.errors import ApiError, ErrorBody
from app.common.idempotency import require_idempotency_key, run_once
from app.core.config import get_settings
from app.db.models import AgentResult, Recommendation, RecommendedItem, TwinState
from app.jobs import queue
from app.nutrition.schemas import TotalsOut
from app.recommend.feedback import FeedbackOut, current_feedback, feedback_out
from app.recommend.service import finish_incomplete
from app.twin.service import get_twin, latest_state

log = logging.getLogger("humantwin.recommend")
router = APIRouter(prefix="/api/v1/recommendations", tags=["recommendations"])
ERRORS: dict[int | str, dict[str, Any]] = {c: {"model": ErrorBody} for c in (400, 401, 404, 409, 422)}

Status = Literal["REQUESTED", "CANDIDATE", "RELEASED", "WITHHELD", "NEEDS_INFORMATION", "INCOMPLETE", "OUTDATED"]
MealType = Literal["breakfast", "lunch", "dinner", "snack"]
Fix = Literal["about", "allergies", "medications", "preferences"]


class AskIn(BaseModel):
    meal_type: MealType | None = None
    local_time: AwareDatetime = Field(
        description="The user's clock with its UTC offset; its date selects today's meals"
    )


class AlternativeIn(BaseModel):
    local_time: AwareDatetime


class CitedSourceOut(BaseModel):
    name: str
    url: str


class CheckOut(BaseModel):
    check_type: Literal["foods_known", "allergies", "medicines", "clinical_limits", "twin_version"]
    result: Literal["PASSED", "FAILED", "UNRESOLVED", "NOT_APPLICABLE", "ERROR"]
    text: str
    rule: str | None = Field(description="Knowledge graph rule (R1-R12), when one decided")
    rule_text: str | None
    sources: list[CitedSourceOut]
    queries_run: int = Field(description="Graph queries stored with this check")


class SentenceOut(BaseModel):
    text: str
    basis: str = Field(description="The recorded input, calculation or source the sentence rests on")


class SuggestedItemOut(BaseModel):
    food_id: uuid.UUID
    name: str
    grams: float
    fdc_id: str
    food_name: str


class SuggestedMealOut(BaseModel):
    catalogue_meal_id: uuid.UUID
    name: str
    name_ar: str | None
    cuisine: str | None
    meal_types: list[str]
    cost_level: str | None
    reviewed: bool
    source: str | None
    items: list[SuggestedItemOut]
    totals: TotalsOut


class ReferenceOut(BaseModel):
    nutrient: str
    kind: str
    value: float
    unit: str
    lower: float | None
    upper: float | None
    status: Literal["below", "within", "above", "part_of_day"]
    source: CitedSourceOut


class TimingStatementOut(BaseModel):
    summary: str
    limits: str | None
    text: str = Field(description="Label text exactly as in the source; not a schedule")
    source_url: str


class TimingOut(BaseModel):
    medication: str
    product: str | None
    statements: list[TimingStatementOut]


class ConsideredOut(BaseModel):
    meal: str
    outcome: Literal["RULE_EXCLUDED", "REJECTED", "RANKED_OUT", "BLOCKED", "NOT_CLEARED"]
    reason: str


class LifestyleRecordOut(BaseModel):
    kind: str
    date: date
    text: str
    use: str | None = None


class LifestyleOut(BaseModel):
    used: list[LifestyleRecordOut]
    recorded_not_used: list[LifestyleRecordOut]
    unavailable: list[str]


class RecommendationOut(BaseModel):
    recommendation_id: uuid.UUID
    status: Status
    created_at: datetime
    local_date: date
    meal_type: MealType | None
    twin_version: int
    message: str | None = Field(description="Why nothing is shown, and the next step")
    fix: Fix | None = Field(description="The profile section where the missing information goes")
    outdated_reason: str | None
    alternative_to: uuid.UUID | None
    meal: SuggestedMealOut | None
    checked_meal: str | None = Field(description="The meal the checks below belong to")
    checks: list[CheckOut]
    reasons: list[SentenceOut]
    limitations: list[SentenceOut]
    references: list[ReferenceOut]
    timing: list[TimingOut]
    considered: list[ConsideredOut]
    lifestyle: LifestyleOut | None = Field(description="Lifestyle records of the last 7 days (FR27)")
    feedback: FeedbackOut | None = Field(description="The user's current answer")
    sources: list[CitedSourceOut]


# R5's own text contains a word no screen may show (product rule 2). The graph keeps its text; the meaning is the same.
_SHOWN_RULE = {
    "R5": "No matching record is found in the searched graph, so this is reported only as "
    '"nothing found in this graph". It never clears a food or a medicine.'
}


def _rule_text(rule: str | None) -> str | None:
    if rule is None or rule in _SHOWN_RULE:
        return _SHOWN_RULE.get(rule or "")
    from rules import RULES  # type: ignore[import-not-found]

    text: str | None = RULES.get(rule)
    return text


async def _out(db: AsyncSession, rec: Recommendation) -> RecommendationOut:
    version = await db.scalar(select(TwinState.version).where(TwinState.state_id == rec.state_id))
    result: dict[str, Any] = (
        await db.scalar(
            select(AgentResult.payload).where(
                AgentResult.recommendation_id == rec.recommendation_id, AgentResult.role == "coordinator"
            )
        )
        or {}
    )
    answer = await current_feedback(db, rec.recommendation_id)
    used = rec.model_config_used or {}
    request = used["request"]
    return RecommendationOut(
        recommendation_id=rec.recommendation_id, status=rec.status, created_at=rec.created_at,
        local_date=request["local_date"], meal_type=request.get("meal_type"), twin_version=int(version or 0),
        message=rec.withhold_reason, fix=result.get("fix"), outdated_reason=rec.outdated_reason,
        alternative_to=request.get("alternative_to"), meal=result.get("meal"), checked_meal=result.get("checked_meal"),
        checks=[
            CheckOut(**{k: c[k] for k in ("check_type", "result", "rule", "sources")},
                     text=" ".join([c["text"], *c["notes"]]), rule_text=_rule_text(c["rule"]), queries_run=c["trace"])
            for c in used.get("shown_checks", [])
        ],
        reasons=result.get("reasons", []), limitations=result.get("limitations", []),
        references=result.get("references", []), timing=result.get("timing", []),
        considered=result.get("considered", []), lifestyle=result.get("lifestyle"),
        feedback=feedback_out(answer) if answer else None, sources=result.get("sources", []),
    )  # fmt: skip


async def _owned(db: AsyncSession, user_id: uuid.UUID, recommendation_id: uuid.UUID) -> Recommendation:
    rec: Recommendation | None = await db.scalar(
        select(Recommendation).where(
            Recommendation.recommendation_id == recommendation_id, Recommendation.user_id == user_id
        )
    )
    if rec is None:
        raise ApiError(404, "not_found", "This recommendation does not exist.")
    return await _expire(db, rec)


async def _expire(db: AsyncSession, rec: Recommendation) -> Recommendation:
    """A request the worker never finished (it was stopped, for example) ends INCOMPLETE, never in endless loading."""
    budget = timedelta(seconds=2 * get_settings().recommendation_timeout_s)
    if rec.status in ("REQUESTED", "CANDIDATE") and datetime.now(UTC) - rec.created_at > budget:
        await finish_incomplete(db, rec, "The check did not finish. Your record is unchanged; try again.")
    return rec


def _day(local_time: datetime) -> str:
    if abs(local_time - datetime.now(UTC)) > timedelta(days=1):
        raise ApiError(422, "validation_error", "The device clock differs too much from the server.", "local_time")
    return local_time.date().isoformat()


def _fingerprint(local_time: datetime, **more: Any) -> dict[str, Any]:
    """What a retry must repeat: the question and its day, not the second it was sent."""
    return {"day": _day(local_time), **more}


async def _request(db: AsyncSession, user_id: uuid.UUID, key: str, request: dict[str, Any]) -> RecommendationOut:
    prior = await db.scalar(
        select(Recommendation).where(Recommendation.user_id == user_id, Recommendation.request_id == key)
    )
    if prior is not None:  # a retry that arrives before the first response was stored
        return await _out(db, prior)
    state = await latest_state(db, (await get_twin(db, user_id)).twin_id)
    if state is None:
        raise ApiError(
            409, "profile_needed", "Fill in your profile first, so there is something to check meals against."
        )
    rec = Recommendation(
        recommendation_id=uuid.uuid4(), user_id=user_id, state_id=state.state_id, status="REQUESTED", request_id=key,
        model_config_used={"request": request},
    )  # fmt: skip
    db.add(rec)
    await db.commit()  # the worker must see the row
    try:
        await asyncio.to_thread(
            queue.enqueue, "app.recommend.job.run_recommendation", str(rec.recommendation_id),
            get_settings().recommendation_timeout_s + 10, recommendation_id=str(rec.recommendation_id),
        )  # fmt: skip
    except Exception:
        log.exception("enqueue failed")
        await finish_incomplete(db, rec, "The recommendation service is not reachable. Try again in a moment.")
    await db.refresh(rec)
    return await _out(db, rec)


@router.post("", status_code=202, response_model=RecommendationOut, responses=ERRORS)
async def ask(body: AskIn, me: Me, db: DB, key: str = Depends(require_idempotency_key)) -> RecommendationOut:
    """ "What should I eat?" Queues the check; poll GET /recommendations/{id} until the status is final."""

    async def work() -> RecommendationOut:
        return await _request(db, me.user_id, key, {"local_date": _day(body.local_time), "meal_type": body.meal_type})

    return await run_once(
        db, user_id=me.user_id, endpoint="POST /recommendations", key=key,
        payload=_fingerprint(body.local_time, meal_type=body.meal_type), model=RecommendationOut, work=work,
    )  # fmt: skip


@router.post("/{recommendation_id}/alternative", status_code=202, response_model=RecommendationOut, responses=ERRORS)
async def another_option(
    recommendation_id: uuid.UUID, body: AlternativeIn, me: Me, db: DB, key: str = Depends(require_idempotency_key)
) -> RecommendationOut:
    """Another meal through the same workflow and the same checks (FR32). Meals already shown are left out."""

    async def work() -> RecommendationOut:
        rec = await _owned(db, me.user_id, recommendation_id)
        if rec.status not in ("RELEASED", "OUTDATED"):
            raise ApiError(409, "nothing_to_replace", "There is no suggested meal to replace. Ask again instead.")
        request = (rec.model_config_used or {})["request"]
        shown = await db.scalars(
            select(RecommendedItem.catalogue_meal_id).where(RecommendedItem.recommendation_id == recommendation_id)
        )
        offered = sorted({*request.get("offered", []), *(str(x) for x in shown)})
        return await _request(
            db, me.user_id, key,
            {"local_date": _day(body.local_time), "meal_type": request.get("meal_type"), "offered": offered,
             "alternative_to": str(recommendation_id)},
        )  # fmt: skip

    return await run_once(
        db, user_id=me.user_id, endpoint=f"POST /recommendations/{recommendation_id}/alternative", key=key,
        payload=_fingerprint(body.local_time), model=RecommendationOut, work=work,
    )  # fmt: skip


@router.get("", response_model=list[RecommendationOut], responses=ERRORS)
async def history(me: Me, db: DB, limit: int = Query(default=10, ge=1, le=50)) -> list[RecommendationOut]:
    """The user's recommendations, newest first. Outdated ones keep their date, twin version and content."""
    rows = await db.scalars(
        select(Recommendation)
        .where(Recommendation.user_id == me.user_id)
        .order_by(Recommendation.created_at.desc())
        .limit(limit)
    )
    return [await _out(db, await _expire(db, r)) for r in rows.all()]


@router.get("/{recommendation_id}", response_model=RecommendationOut, responses=ERRORS)
async def read(recommendation_id: uuid.UUID, me: Me, db: DB) -> RecommendationOut:
    return await _out(db, await _owned(db, me.user_id, recommendation_id))
