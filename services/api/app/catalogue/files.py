"""The curated data files in data/catalogue: meals.yaml (the meal catalogue) and food_aliases.csv (food names)."""

import csv
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from app.core.config import REPO_ROOT
from app.db.models.enums import ALIAS_LANGUAGES, COST_LEVELS, MEAL_TYPES

CATALOGUE_DIR = REPO_ROOT / "data" / "catalogue"
MEALS_FILE = CATALOGUE_DIR / "meals.yaml"
ALIASES_FILE = CATALOGUE_DIR / "food_aliases.csv"
SUBSET_EXTRA = REPO_ROOT / "data" / "fdc" / "subset_extra.txt"


class Ingredient(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=200)
    fdc_id: int = Field(gt=0)
    grams: float = Field(gt=0, le=2000)
    kg: str = Field(min_length=1, max_length=200)  # KG name or id; must resolve to exactly one entity
    contains: list[str] = Field(default_factory=list)  # KG source ingredients of a prepared food
    note: str | None = None


class CatalogueEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{1,78}$")
    name: str = Field(min_length=1, max_length=200)
    name_ar: str | None = None
    cuisine: str = Field(min_length=1, max_length=100)
    meal_types: list[str] = Field(min_length=1)
    tags: list[str] = Field(default_factory=list)
    cost_level: str
    curator: str
    source: str
    reviewed: bool
    fixture: bool = False
    ingredients: list[Ingredient] = Field(min_length=1, max_length=30)

    @field_validator("meal_types")
    @classmethod
    def _meal_types(cls, v: list[str]) -> list[str]:
        bad = [x for x in v if x not in MEAL_TYPES]
        if bad:
            raise ValueError(f"unknown meal type {bad}; use {list(MEAL_TYPES)}")
        return v

    @field_validator("cost_level")
    @classmethod
    def _cost(cls, v: str) -> str:
        if v not in COST_LEVELS:
            raise ValueError(f"cost_level must be one of {list(COST_LEVELS)}")
        return v


class AliasRow(BaseModel):
    alias: str = Field(min_length=1, max_length=200)
    language: str
    fdc_id: int = Field(gt=0)
    curator: str | None = None
    source: str | None = None

    @field_validator("language")
    @classmethod
    def _lang(cls, v: str) -> str:
        if v not in ALIAS_LANGUAGES:
            raise ValueError(f"language must be one of {list(ALIAS_LANGUAGES)}")
        return v


class Problem(BaseModel):
    meal: str
    reasons: list[str]


def read_meals(path: Path = MEALS_FILE) -> tuple[list[CatalogueEntry], list[Problem]]:
    """Parse the YAML. Entries that are malformed are returned as problems, not raised."""
    doc: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    defaults = doc.get("defaults") or {}
    entries: list[CatalogueEntry] = []
    problems: list[Problem] = []
    seen: set[str] = set()
    for i, raw in enumerate(doc.get("meals") or []):
        label = str(raw.get("id") or f"meal #{i + 1}") if isinstance(raw, dict) else f"meal #{i + 1}"
        try:
            entry = CatalogueEntry.model_validate({**defaults, **raw})
        except ValidationError as exc:
            reasons = [f"{'.'.join(str(x) for x in e['loc'])}: {e['msg']}" for e in exc.errors()]
            problems.append(Problem(meal=label, reasons=reasons))
            continue
        if entry.id in seen:
            problems.append(Problem(meal=entry.id, reasons=["duplicate id"]))
            continue
        seen.add(entry.id)
        entries.append(entry)
    return entries, problems


def read_aliases(path: Path = ALIASES_FILE) -> list[AliasRow]:
    with path.open(newline="", encoding="utf-8") as fh:
        return [AliasRow.model_validate(row) for row in csv.DictReader(fh)]


def referenced_fdc_ids() -> set[str]:
    """Every FDC id the catalogue, the aliases and the tests use (the committed subset holds exactly these)."""
    entries, _ = read_meals()
    ids = {str(i.fdc_id) for e in entries for i in e.ingredients}
    ids |= {str(a.fdc_id) for a in read_aliases()}
    for line in SUBSET_EXTRA.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            ids.add(line)
    return ids
