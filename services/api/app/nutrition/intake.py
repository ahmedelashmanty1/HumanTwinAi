"""Meals -> nutrient totals per meal, per day and per period, and the intake summary the twin keeps (FR11)."""

import uuid
from collections import defaultdict
from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import FoodItem, Meal
from app.nutrition.calculator import Item, rounded, totals
from app.nutrition.nutrients import CORE
from app.nutrition.service import foods_by_id, per_100g

INTAKE_DAYS = 7  # the twin keeps the most recent 7 days that have meals


def current_meals(user_id: uuid.UUID) -> Select[Meal]:
    """Meals that count: confirmed, not replaced by a correction, not deleted."""
    return select(Meal).where(
        Meal.user_id == user_id,
        Meal.replaced_by.is_(None),
        Meal.deleted_at.is_(None),
        Meal.confirmation_status == "confirmed",
    )


async def items_by_meal(db: AsyncSession, meal_ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, list[FoodItem]]:
    out: dict[uuid.UUID, list[FoodItem]] = defaultdict(list)
    if not meal_ids:
        return out
    rows = await db.scalars(select(FoodItem).where(FoodItem.meal_id.in_(meal_ids)).order_by(FoodItem.seq))
    for fi in rows.all():
        out[fi.meal_id].append(fi)
    return out


def grams_of(fi: FoodItem) -> Decimal | None:
    return fi.confirmed_grams if fi.confirmed_grams is not None else None


async def calc_items(db: AsyncSession, food_items: Sequence[FoodItem]) -> list[Item]:
    """Calculator input for confirmed food items. An item without a matched food or grams has every value unknown."""
    foods = await foods_by_id(db, [fi.food_id for fi in food_items if fi.food_id])
    values = await per_100g(db, foods.keys())
    out = []
    for fi in food_items:
        food = foods.get(fi.food_id) if fi.food_id else None
        grams = grams_of(fi)
        if food is None or grams is None:
            out.append(Item("Unmatched food" if food is None else food.food_name, grams or Decimal(0), {}))
        else:
            out.append(Item(food.food_name, grams, values.get(food.food_id, {})))
    return out


async def day_totals(db: AsyncSession, meals: Sequence[Meal]) -> dict[date, tuple[int, list[Item]]]:
    by_meal = await items_by_meal(db, [m.meal_id for m in meals])
    all_items = [fi for m in meals for fi in by_meal.get(m.meal_id, [])]
    calc = dict(zip([id(fi) for fi in all_items], await calc_items(db, all_items), strict=True))
    out: dict[date, tuple[int, list[Item]]] = {}
    for m in meals:
        if m.local_date is None:
            continue
        count, items = out.get(m.local_date, (0, []))
        out[m.local_date] = (count + 1, items + [calc[id(fi)] for fi in by_meal.get(m.meal_id, [])])
    return out


def _s(value: Decimal | None) -> str | None:
    return None if value is None else format(rounded(value), "f")


async def recent_intake(db: AsyncSession, user_id: uuid.UUID) -> dict[str, Any]:
    """The twin's intake section: per day (user's local date) meal count and core nutrient totals."""
    dates = (
        await db.scalars(
            select(Meal.local_date)
            .where(current_meals(user_id).whereclause)  # type: ignore[arg-type]
            .where(Meal.local_date.is_not(None))
            .distinct()
            .order_by(Meal.local_date.desc())
            .limit(INTAKE_DAYS)
        )
    ).all()
    if not dates:
        return {"window_days": INTAKE_DAYS, "days": {}}
    meals = (await db.scalars(current_meals(user_id).where(Meal.local_date.in_(dates)))).all()
    days = {}
    for d, (count, items) in (await day_totals(db, meals)).items():
        t = totals(items, CORE)
        days[d.isoformat()] = {
            "meals": count,
            "complete": all(x.complete for x in t.values()),
            "nutrients": {k: _s(t[k].value) for k in CORE},
        }
    return {"window_days": INTAKE_DAYS, "days": dict(sorted(days.items(), reverse=True))}
