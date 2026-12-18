"""Map predicted food names to FoodData Central records and knowledge-graph entities (INC-03 task 5).

A predicted name is mapped with the same food search people use (alias table first, then names); only an alias or a
name match is pre-selected. A "similar" match is offered but not pre-selected, and with no match the candidate has no
food until the user picks one: unknown names are never guessed. Everything here stays a prediction until Confirm.
"""

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.analyzer.base import Prediction
from app.db.models import CatalogueMeal
from app.kg.bridge import KnowledgeGraph
from app.nutrition.service import search

MATCH = {-1: "fdc_id", 0: "alias", 1: "alias", 2: "name", 3: "name", 4: "similar"}
OPTIONS = 4


async def catalogue_contains(db: AsyncSession) -> dict[str, list[dict[str, str]]]:
    """FDC id -> the KG source ingredients ({id, name}) the catalogue declares for it (pita bread -> wheat)."""
    found: dict[str, dict[str, dict[str, str]]] = {}
    for rows in (await db.scalars(select(CatalogueMeal.kg_ingredients))).all():
        for ing in rows or []:
            fdc = str(ing.get("fdc_id") or "")
            for c in ing.get("contains") or []:
                if fdc and c.get("id"):
                    found.setdefault(fdc, {})[c["id"]] = {
                        "id": c["id"],
                        "name": c.get("input") or c.get("name") or c["id"],
                    }
    return {k: sorted(v.values(), key=lambda c: c["name"]) for k, v in found.items()}


def _kg(kg: KnowledgeGraph, name: str) -> dict[str, Any] | None:
    if not kg.ok:
        return None
    try:
        r = kg.resolve_food(name)
    except Exception:
        return None
    entity = r.get("entity") or {}
    return {"status": r.get("status"), "id": entity.get("id"), "name": entity.get("name")}


async def map_predictions(db: AsyncSession, kg: KnowledgeGraph, preds: list[Prediction]) -> list[dict[str, Any]]:
    contains = await catalogue_contains(db)
    out: list[dict[str, Any]] = []
    for i, p in enumerate(preds):
        rows = await search(db, p.name, OPTIONS)
        options = [
            {
                "food_id": str(r["food_id"]),
                "fdc_id": r["source_id"],
                "name": r["food_name"],
                "match": MATCH[r["tier"]],
                "energy_kcal_per_100g": None if r["kcal"] is None else float(r["kcal"]),
            }
            for r in rows
        ]
        chosen = next((o for o in options if o["match"] != "similar"), None)
        out.append(
            {
                "index": i,
                "predicted_name": p.name,
                "estimate_grams": p.grams,
                "food": chosen,
                "match": chosen["match"] if chosen else ("similar" if options else "none"),
                "options": options,
                "kg": _kg(kg, p.name),
                "contains": [c["name"] for c in contains.get(chosen["fdc_id"], [])] if chosen else [],
                "contains_kg": [c["id"] for c in contains.get(chosen["fdc_id"], [])] if chosen else [],
            }
        )
    return out


def allergy_flags(
    kg: KnowledgeGraph, candidates: list[dict[str, Any]], allergy_groups: list[str]
) -> dict[int, list[dict[str, Any]]]:
    """Ask the KG which predicted foods (or their declared source ingredients) match the user's allergen groups.

    Every item is sent as "predicted", so a match is POTENTIAL_ALLERGEN_REQUIRES_CONFIRMATION (R9): the app must ask
    the user to confirm, and a prediction never clears an allergy. Returns {candidate index: [matches]}.
    """
    if not candidates or not allergy_groups:
        return {}
    items = [
        {
            "name": c["predicted_name"],
            "status": "predicted",
            "ingredients": [{"name": x, "status": "predicted"} for x in c.get("contains_kg", [])],
        }
        for c in candidates
    ]
    result = kg.check_meal({"person": {"allergies": allergy_groups}, "meal": {"items": items}})
    flags: dict[int, list[dict[str, Any]]] = {}
    for m in result["allergy"]["potential_matches"] + result["allergy"]["confirmed_matches"]:
        index = int(m["path"].split("[")[1].split("]")[0])
        c = candidates[index]
        via = dict(zip(c.get("contains_kg", []), c.get("contains", []), strict=False)).get(
            m["ingredient"], m["ingredient"]
        )
        if all(f["allergen_id"] != m["id"] for f in flags.setdefault(index, [])):  # once per allergen and food
            flags[index].append({"allergen_id": m["id"], "allergen": m["name"], "via": via})
    return flags
