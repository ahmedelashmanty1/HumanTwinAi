"""Food search and food detail (FR05, FR10). Reference data: readable by any signed-in user, never written by users."""

import uuid
from typing import Any, Literal

from fastapi import APIRouter, Query
from sqlalchemy import select

from app.auth.deps import DB, Me
from app.common.errors import ApiError, ErrorBody
from app.db.models import Food, FoodAlias
from app.nutrition.nutrients import CORE, NUTRIENTS
from app.nutrition.schemas import FoodHit, FoodOut, FoodSearchOut, Per100gOut, PortionOut
from app.nutrition.service import fdc_url, per_100g, portions, search

router = APIRouter(prefix="/api/v1/foods", tags=["foods"])
ERRORS: dict[int | str, dict[str, Any]] = {401: {"model": ErrorBody}, 404: {"model": ErrorBody}}

NOT_FOUND = "Not found. Try another name or the FDC id, or ask the team to add this food."
ONLY_SIMILAR = "No exact match. These names are only similar: check the name before choosing."
MATCH: dict[int, Literal["fdc_id", "alias", "name", "similar"]] = {
    -1: "fdc_id",
    0: "alias",
    1: "alias",
    2: "name",
    3: "name",
    4: "similar",
}


@router.get("/search", response_model=FoodSearchOut, responses=ERRORS)
async def search_foods(
    me: Me, db: DB, q: str = Query(min_length=1, max_length=100), limit: int = Query(20, ge=1, le=50)
) -> FoodSearchOut:
    """Find FoodData Central foods by name, curated alias (Arabic/Egyptian) or FDC id. Nothing is chosen for you:
    with no match the answer says "not found" instead of guessing."""
    rows = await search(db, q, limit)
    hits = [
        FoodHit(
            food_id=r["food_id"],
            fdc_id=r["source_id"],
            name=r["food_name"],
            data_type=r["data_type"],
            category=r["category"],
            match=MATCH[r["tier"]],
            matched_alias=r["alias"] if r["tier"] in (0, 1) else None,
            energy_kcal_per_100g=None if r["kcal"] is None else float(r["kcal"]),
        )
        for r in rows
    ]
    message = None
    if not hits:
        message = NOT_FOUND
    elif all(h.match == "similar" for h in hits):
        message = ONLY_SIMILAR
    return FoodSearchOut(query=q, results=hits, message=message)


@router.get("/{food_id}", response_model=FoodOut, responses=ERRORS)
async def get_food(food_id: uuid.UUID, me: Me, db: DB) -> FoodOut:
    """One food: FDC values per 100 g (unknown ones listed), household portions and the FDC source link."""
    food = await db.get(Food, food_id)
    if food is None:
        raise ApiError(404, "not_found", "No food with this ID.")
    values = (await per_100g(db, [food_id])).get(food_id, {})
    aliases = (await db.scalars(select(FoodAlias.alias).where(FoodAlias.food_id == food_id))).all()
    return FoodOut(
        food_id=food.food_id,
        fdc_id=food.source_id,
        name=food.food_name,
        data_type=food.data_type,
        category=food.category,
        release=food.fdc_release,
        source_url=fdc_url(food.source_id),
        per_100g=[
            Per100gOut(
                key=n.key, label=n.label, unit=n.unit, value=None if n.key not in values else float(values[n.key])
            )
            for n in NUTRIENTS
            if n.key in values or n.key in CORE
        ],
        unknown=[n.label for n in NUTRIENTS if n.key in CORE and n.key not in values],
        portions=[
            PortionOut(portion_id=p.portion_id, label=p.label, gram_weight=float(p.gram_weight))
            for p in await portions(db, food_id)
        ],
        aliases=sorted(set(aliases)),
    )
