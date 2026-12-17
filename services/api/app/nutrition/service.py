"""Reads of the FDC reference data: per-100 g nutrient values, portions and food search (FR05, FR10)."""

import re
import uuid
from collections import defaultdict
from collections.abc import Iterable
from decimal import Decimal
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Food, FoodNutrient, FoodPortion
from app.nutrition.names import normalize_name


def fdc_url(fdc_id: str) -> str:
    return f"https://fdc.nal.usda.gov/food-details/{fdc_id}/nutrients"


async def per_100g(db: AsyncSession, food_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, dict[str, Decimal]]:
    """Nutrient values per 100 g for each food. A nutrient FDC does not report is absent (unknown), never zero."""
    ids = list(set(food_ids))
    out: dict[uuid.UUID, dict[str, Decimal]] = defaultdict(dict)
    if not ids:
        return out
    rows = await db.execute(
        select(FoodNutrient.food_id, FoodNutrient.nutrient_name, FoodNutrient.amount).where(
            FoodNutrient.food_id.in_(ids)
        )
    )
    for food_id, key, amount in rows.all():
        out[food_id][key] = amount
    return out


async def foods_by_id(db: AsyncSession, food_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, Food]:
    ids = list(set(food_ids))
    if not ids:
        return {}
    return {f.food_id: f for f in (await db.scalars(select(Food).where(Food.food_id.in_(ids)))).all()}


async def portions(db: AsyncSession, food_id: uuid.UUID) -> list[FoodPortion]:
    rows = await db.scalars(
        select(FoodPortion).where(FoodPortion.food_id == food_id).order_by(FoodPortion.seq, FoodPortion.gram_weight)
    )
    return list(rows.all())


# ---- search -------------------------------------------------------------------------------------------------------

_WORD = re.compile(r"\w+")

# Tiers: 0 exact alias, 1 alias contains the query, 2 name starts with the query, 3 every query word starts a word in
# the name, 4 similar spelling (trigram). Only tiers 0-3 are matches; tier 4 is offered as "similar, check it".
_SEARCH_SQL = text(
    """
    WITH hits AS (
        SELECT a.food_id, 0 AS tier, a.alias AS alias FROM food_alias a WHERE a.alias_key = :key
        UNION ALL
        SELECT a.food_id, 1, a.alias FROM food_alias a WHERE a.alias_key LIKE :contains AND a.alias_key <> :key
        UNION ALL
        SELECT f.food_id, CASE WHEN lower(f.food_name) LIKE :prefix THEN 2 ELSE 3 END, NULL
          FROM food f WHERE f.food_name ~* :all_words
        UNION ALL
        SELECT f.food_id, 4, NULL FROM food f WHERE f.food_name % :key
        UNION ALL
        SELECT a.food_id, 4, a.alias FROM food_alias a WHERE a.alias_key % :key
    ), best AS (
        SELECT food_id, min(tier) AS tier,
               (array_agg(alias ORDER BY tier, alias) FILTER (WHERE alias IS NOT NULL))[1] AS alias
          FROM hits GROUP BY food_id
    )
    SELECT f.food_id, f.source_id, f.food_name, f.data_type, f.category, b.tier, b.alias,
           similarity(f.food_name, :key) AS sim,
           (SELECT n.amount FROM food_nutrient n
             WHERE n.food_id = f.food_id AND n.nutrient_name = 'energy_kcal') AS kcal
      FROM best b JOIN food f ON f.food_id = b.food_id
     ORDER BY b.tier,
              lower(split_part(f.food_name, ',', 1)) = ANY(:head) DESC,  -- "Rice, white" before "Rice crackers"
              sim DESC, length(f.food_name), f.food_name
     LIMIT :limit
    """
)


def _all_words_regex(key: str) -> str:
    words = [w for w in _WORD.findall(key) if w]
    stems = [w[:-1] if len(w) > 3 and w.endswith("s") else w for w in words]  # "eggs" finds "Egg, whole"
    # Postgres ARE: one lookahead per word, each anchored at a word start (\m). Words are \w only (no regex syntax).
    return "".join(f"(?=.*\\m{re.escape(s)})" for s in stems) or "(?!)"


async def search(db: AsyncSession, query: str, limit: int = 20) -> list[dict[str, Any]]:
    key = normalize_name(query)
    if not key:
        return []
    if key.isdigit():  # an FDC id
        food = await db.scalar(select(Food).where(Food.source_id == key))
        if food is None:
            return []
        kcal = await db.scalar(
            select(FoodNutrient.amount).where(
                FoodNutrient.food_id == food.food_id, FoodNutrient.nutrient_name == "energy_kcal"
            )
        )
        return [
            {
                "food_id": food.food_id, "source_id": food.source_id, "food_name": food.food_name,
                "data_type": food.data_type, "category": food.category, "tier": -1, "alias": None, "kcal": kcal,
            }
        ]  # fmt: skip
    escaped = key.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    rows = await db.execute(
        _SEARCH_SQL,
        {
            "key": key,
            "contains": f"%{escaped}%",
            "prefix": f"{escaped}%",
            "all_words": _all_words_regex(key),
            "head": [key, *_WORD.findall(key)],
            "limit": limit,
        },
    )
    return [dict(r._mapping) for r in rows]
