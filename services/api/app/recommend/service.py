"""Runs one recommendation request and stores everything it used (FR22-FR32, NFR11); marks old ones outdated (FR39)."""

import asyncio
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    AgentResult,
    Evidence,
    Feedback,
    Meal,
    ProfessionalReview,
    Recommendation,
    RecommendationEvidence,
    RecommendedItem,
    SafetyCheck,
    TwinState,
)
from app.kg.bridge import get_kg
from app.nutrition.calculator import Total, totals
from app.nutrition.intake import current_meals, day_totals
from app.nutrition.nutrients import CORE
from app.recommend import explain
from app.recommend.coordinator import Coordinator, Outcome
from app.recommend.interfaces import Context
from app.recommend.roles import (
    RANKING_VERSION,
    CataloguePlanner,
    LifestyleContext,
    PreferenceRules,
    RuleSafetyChecker,
    TwinVersionGuard,
    dislike_hit,
)
from app.safety.checks import OK, Check, clinical_limits, references
from app.safety.dri import get_dri
from app.safety.evidence import KnowledgeEvidence
from app.safety.signature import changed_parts
from app.twin.service import get_twin, latest_state

MAX_RECHECKS = 3
RECENT_DAYS = 3
ENGINE_VERSION = "safety-1"


async def today_totals(db: AsyncSession, user_id: uuid.UUID, day: date) -> tuple[dict[str, Total], int]:
    meals = (await db.scalars(current_meals(user_id).where(Meal.local_date == day))).all()
    count, items = (await day_totals(db, meals)).get(day, (0, []))
    return totals(items, CORE), count


async def _meal_ids(db: AsyncSession, query: Any) -> frozenset[uuid.UUID]:
    return frozenset((await db.scalars(query)).all())


async def load_context(db: AsyncSession, user_id: uuid.UUID, request: dict[str, Any]) -> Context:
    twin = await get_twin(db, user_id)
    state = await latest_state(db, twin.twin_id)
    assert state is not None  # the API refuses a request before the first version
    day = date.fromisoformat(request["local_date"])
    today, count = await today_totals(db, user_id, day)
    items = select(RecommendedItem.catalogue_meal_id).join(
        Recommendation, Recommendation.recommendation_id == RecommendedItem.recommendation_id
    )
    rejected = items.join(
        ProfessionalReview, ProfessionalReview.recommendation_id == Recommendation.recommendation_id
    ).where(Recommendation.user_id == user_id, ProfessionalReview.decision == "reject")
    recent = items.where(
        Recommendation.user_id == user_id, Recommendation.created_at > datetime.now(UTC) - timedelta(days=RECENT_DAYS)
    )
    return Context(
        user_id=user_id, state_id=state.state_id, version=state.version, snapshot=state.snapshot, local_date=day,
        meal_type=request.get("meal_type"), today=today, today_meals=count,
        rejected=await _meal_ids(db, rejected), recent=await _meal_ids(db, recent),
        offered=frozenset(uuid.UUID(x) for x in request.get("offered", [])),
    )  # fmt: skip


async def generate(db: AsyncSession, recommendation_id: uuid.UUID) -> str:
    """Take one REQUESTED recommendation to its final status."""
    rec = await db.get(Recommendation, recommendation_id, with_for_update=True)
    if rec is None or rec.status != "REQUESTED":
        await db.rollback()
        return "skipped"
    await db.commit()
    request = dict((rec.model_config_used or {})["request"])
    evidence, dri = KnowledgeEvidence(get_kg()), get_dri()
    checker = RuleSafetyChecker(evidence, dri)
    coordinator = Coordinator(checker, PreferenceRules(dri), LifestyleContext(dri))
    candidates = await CataloguePlanner().candidates(db)
    rechecks: list[Check] = []

    for _ in range(MAX_RECHECKS + 1):
        ctx = await load_context(db, rec.user_id, request)
        await db.commit()  # do not hold a snapshot of the database while the rules run
        out = await asyncio.to_thread(coordinator.select, candidates, ctx)
        if out.pick is not None:
            rec.status = "CANDIDATE"
            await db.commit()
        guard = await TwinVersionGuard().check(db, ctx)  # locks the twin row until the commit below
        if guard.result != "PASSED":
            rechecks.append(guard)
            await db.commit()
            continue
        if out.pick is not None:
            out.run, final = await asyncio.to_thread(checker.validate, out.pick, ctx)
            if final != "RELEASED":  # for example the graph stopped answering between the two runs
                bad = [c.text for c in out.run.checks if c.result not in OK]
                out.status, out.pick, out.message = final, None, " ".join(bad)
            out.roles.append(("final_validator", final.lower(), {"checks_run": len(out.run.checks) + 1}))
        await _store(db, rec, ctx, out, guard, rechecks, evidence.version)
        await db.commit()
        return rec.status
    await finish_incomplete(db, rec, "Your record kept changing during the check. Nothing was lost; try again.")
    return rec.status


async def finish_incomplete(db: AsyncSession, rec: Recommendation, reason: str) -> None:
    rec.status, rec.withhold_reason = "INCOMPLETE", reason
    await db.commit()


def _check_row(rec_id: uuid.UUID, meal: str | None, check: Check) -> SafetyCheck:
    detail = check.as_dict()
    for key in ("check_type", "result", "rule"):
        detail.pop(key)
    return SafetyCheck(
        check_id=uuid.uuid4(), recommendation_id=rec_id, check_type=check.check_type, result=check.result,
        rule_id=check.rule, detail={"meal": meal} | detail,
    )  # fmt: skip


async def _store(
    db: AsyncSession, rec: Recommendation, ctx: Context, out: Outcome, guard: Check, rechecks: list[Check],
    kg_version: dict[str, Any],
) -> None:  # fmt: skip
    rid = rec.recommendation_id
    rec.state_id, rec.status = ctx.state_id, out.status
    lifestyle = next(p for role, _, p in out.roles if role == "lifestyle_advisor")
    shown: list[Check] = []
    if out.run is not None:
        last = guard if out.pick else Check("twin_version", "NOT_APPLICABLE", "Stopped earlier, so it was not reached.")
        shown = [*out.run.checks, last]
    result: dict[str, Any] = {
        "message": out.message, "fix": out.fix, "checked_meal": out.checked.name if out.checked else None,
        "considered": [
            {"meal": x.excluded.candidate.name, "outcome": x.excluded.outcome, "reason": x.excluded.reason}
            for x in out.considered
        ],
        "timing": out.run.timing if out.run and out.pick else [],
        "rechecked_from": [c.numbers["used"] for c in rechecks],
    }  # fmt: skip
    if out.pick is not None and out.run is not None:
        c = out.pick
        refs = references(c.totals, ctx.snapshot, ctx.local_date, get_dri())
        why, limits = explain.reasons(out.run, out.reasons), explain.limitations(c, out.run, ctx, lifestyle)
        srcs = explain.sources(c, out.run, refs)
        result |= {
            "reasons": [r.as_dict() for r in why], "limitations": [r.as_dict() for r in limits],
            "references": refs, "sources": srcs, "lifestyle": lifestyle,
            "meal": {
                "catalogue_meal_id": str(c.meal_id), "name": c.name, "name_ar": c.name_ar, "cuisine": c.cuisine,
                "meal_types": list(c.meal_types), "cost_level": c.cost_level, "reviewed": c.reviewed,
                "source": c.source,
                "items": [
                    {"food_id": str(i.food_id), "name": i.name, "grams": float(i.grams), "fdc_id": i.fdc_id,
                     "food_name": i.fdc_name}
                    for i in c.items
                ],
                "totals": explain.totals_out(c),
            },
        }  # fmt: skip
        rec.explanation = " ".join(r.text for r in why)
        db.add(RecommendedItem(item_id=uuid.uuid4(), recommendation_id=rid, catalogue_meal_id=c.meal_id, rank=1))
        for evidence_id in await _evidence(db, srcs):
            db.add(RecommendationEvidence(rec_evidence_id=uuid.uuid4(), recommendation_id=rid, evidence_id=evidence_id))
    else:
        rec.withhold_reason = out.message
    name = out.checked.slug if out.checked else None
    db.add_all([_check_row(rid, name, c) for c in shown])
    db.add_all([_check_row(rid, name, c) for c in rechecks])
    db.add_all([_check_row(rid, x.excluded.candidate.slug, c) for x in out.considered for c in x.checks])
    for role, status, payload in [*out.roles, ("coordinator", out.status.lower(), result)]:
        db.add(
            AgentResult(
                agent_result_id=uuid.uuid4(), recommendation_id=rid, role=role, status=status, payload=payload,
                state_version=ctx.version,
            )
        )  # fmt: skip
    rec.model_config_used = {
        **(rec.model_config_used or {}),
        "arrangement": "A0", "language_model": None, "safety_engine": ENGINE_VERSION, "ranking": RANKING_VERSION,
        "knowledge_graph": kg_version, "twin_version": ctx.version, "today_meals": ctx.today_meals,
        "shown_checks": [c.as_dict() | {"trace": len(c.trace)} for c in shown],
    }  # fmt: skip
    await db.flush()


async def _evidence(db: AsyncSession, sources: list[dict[str, str]]) -> list[uuid.UUID]:
    out = []
    for s in sources:
        name, ref = s["name"][:200], s["url"]
        row = await db.scalar(
            select(Evidence).where(Evidence.source_name == name, Evidence.passage_ref == ref).limit(1)
        )
        if row is None:
            row = Evidence(evidence_id=uuid.uuid4(), source_name=name, passage_ref=ref)
            db.add(row)
            await db.flush()
        out.append(row.evidence_id)
    return out


async def mark_outdated(db: AsyncSession, user_id: uuid.UUID, state: TwinState) -> int:
    """Called for every new twin version. A released recommendation whose inputs changed becomes OUTDATED with the
    reason; its original twin version, date and content stay as they were."""
    rows = (
        await db.execute(
            select(Recommendation, TwinState.snapshot)
            .join(TwinState, TwinState.state_id == Recommendation.state_id)
            .where(Recommendation.user_id == user_id, Recommendation.status == "RELEASED")
        )
    ).all()
    if not rows:
        return 0
    meals = {c.meal_id: c for c in await CataloguePlanner().candidates(db)}
    picks = {
        rid: mid
        for rid, mid in (
            await db.execute(
                select(RecommendedItem.recommendation_id, RecommendedItem.catalogue_meal_id).where(
                    RecommendedItem.recommendation_id.in_([r.recommendation_id for r, _ in rows])
                )
            )
        ).all()
    }
    answered = set(
        await db.scalars(
            select(Feedback.recommendation_id).where(Feedback.user_id == user_id, Feedback.replaced_by.is_(None))
        )
    )
    count = 0
    for rec, used in rows:
        meal = meals.get(picks.get(rec.recommendation_id, uuid.UUID(int=0)))
        parts = changed_parts(used, state.snapshot)
        reason = None
        if parts:
            reason = f"This changed after the suggestion was made: {', '.join(parts)}."
        elif rec.recommendation_id in answered:
            # The user already acted on it. A new dislike, or this very meal now being in the day's totals, belongs to
            # the next request. A changed allergy, medicine, condition, goal or rule is still reported above.
            continue
        elif meal is not None and (hit := dislike_hit(meal, state.snapshot)):
            reason = f"You added {hit} to the foods you do not like, and this meal has it."
        elif meal is not None:
            day = date.fromisoformat((rec.model_config_used or {})["request"]["local_date"])
            if day >= (datetime.now(UTC) - timedelta(days=1)).date():
                today, _ = await today_totals(db, user_id, day)
                limit = clinical_limits(state.snapshot, meal.totals, today, day, get_dri())
                if limit.result == "FAILED":
                    reason = f"Your record for the day changed. {limit.text}"
        if reason:
            rec.status = "OUTDATED"
            rec.outdated_reason = f"{reason} It was made on version {await _version(db, rec.state_id)} of your twin."
            count += 1
    await db.flush()
    return count


async def _version(db: AsyncSession, state_id: uuid.UUID) -> int:
    return int(await db.scalar(select(TwinState.version).where(TwinState.state_id == state_id)) or 0)
