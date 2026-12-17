"""Shapes shared by the food, meal and totals endpoints."""

import uuid
from typing import Literal

from pydantic import BaseModel, Field


class NutrientOut(BaseModel):
    key: str
    label: str
    unit: str
    value: float | None = Field(description="Sum of the known part; null when no food has a value (unknown)")
    complete: bool = Field(description="False when at least one food has no value for this nutrient")
    missing_from: list[str] = Field(description="Foods without a value for this nutrient (unknown, not zero)")


class TotalsOut(BaseModel):
    complete: bool = Field(description="False if any nutrient is incomplete: show the totals as 'at least'")
    nutrients: list[NutrientOut]


class FoodHit(BaseModel):
    food_id: uuid.UUID
    fdc_id: str
    name: str
    data_type: str | None
    category: str | None
    match: Literal["fdc_id", "alias", "name", "similar"]
    matched_alias: str | None
    energy_kcal_per_100g: float | None


class FoodSearchOut(BaseModel):
    query: str
    results: list[FoodHit]
    message: str | None


class PortionOut(BaseModel):
    portion_id: uuid.UUID
    label: str
    gram_weight: float


class Per100gOut(BaseModel):
    key: str
    label: str
    unit: str
    value: float | None


class FoodOut(BaseModel):
    food_id: uuid.UUID
    fdc_id: str
    name: str
    data_type: str | None
    category: str | None
    release: str | None
    source_url: str
    per_100g: list[Per100gOut]
    unknown: list[str] = Field(description="Main nutrients FDC does not report for this food (unknown, not zero)")
    portions: list[PortionOut]
    aliases: list[str]
