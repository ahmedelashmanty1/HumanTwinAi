"""ERD-1 reference data (loaded by scripts, never changed by users): food, food_nutrient, catalogue, evidence.

Food-drug interactions are NOT stored here: they are read from the knowledge graph at check time (ERD-1 note).
A missing nutrient is an absent food_nutrient row, never a zero (FR10).
"""

import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import Boolean, ForeignKey, Numeric, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, uuid_pk


class Food(Base):
    __tablename__ = "food"

    food_id: Mapped[uuid_pk]
    food_name: Mapped[str] = mapped_column(String(300), index=True)
    source_id: Mapped[str] = mapped_column(String(40), unique=True)  # FoodData Central fdc_id


class FoodNutrient(Base):
    __tablename__ = "food_nutrient"

    food_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("food.food_id", ondelete="CASCADE"), primary_key=True)
    nutrient_name: Mapped[str] = mapped_column(String(120), primary_key=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 4))
    unit: Mapped[str] = mapped_column(String(20))


class CatalogueMeal(Base):
    __tablename__ = "catalogue_meal"

    catalogue_meal_id: Mapped[uuid_pk]
    name: Mapped[str] = mapped_column(String(200))
    cuisine: Mapped[str | None] = mapped_column(String(100))
    # MVP extensions: traceable catalogue, ranking by preference and budget (FR28)
    curator: Mapped[str | None] = mapped_column(String(200))
    source: Mapped[str | None] = mapped_column(Text)
    reviewed: Mapped[bool] = mapped_column(Boolean, default=False)
    kg_ingredients: Mapped[list[Any] | None] = mapped_column(JSONB)
    tags: Mapped[dict[str, Any] | None] = mapped_column(JSONB)


class CatalogueMealItem(Base):
    __tablename__ = "catalogue_meal_item"

    catalogue_item_id: Mapped[uuid_pk]
    catalogue_meal_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("catalogue_meal.catalogue_meal_id", ondelete="CASCADE"), index=True
    )
    food_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("food.food_id"))
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    unit_grams: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))  # MVP extension


class Evidence(Base):
    __tablename__ = "evidence"

    evidence_id: Mapped[uuid_pk]
    source_name: Mapped[str] = mapped_column(String(200))
    passage_ref: Mapped[str] = mapped_column(Text)
