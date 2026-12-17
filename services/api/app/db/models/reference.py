"""ERD-1 reference data (loaded by scripts, never changed by users): food, food_nutrient, catalogue, evidence.

Food-drug interactions are NOT stored here: they are read from the knowledge graph at check time (ERD-1 note).
A missing nutrient is an absent food_nutrient row, never a zero (FR10).
"""

import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import Boolean, ForeignKey, Index, Integer, Numeric, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, uuid_pk
from app.db.models.enums import ALIAS_LANGUAGES, FOOD_DATA_TYPES, one_of


class Food(Base):
    __tablename__ = "food"
    __table_args__ = (
        one_of("data_type", FOOD_DATA_TYPES),
        Index("ix_food_name_trgm", "food_name", postgresql_using="gin", postgresql_ops={"food_name": "gin_trgm_ops"}),
    )

    food_id: Mapped[uuid_pk]
    food_name: Mapped[str] = mapped_column(String(300), index=True)
    source_id: Mapped[str] = mapped_column(String(40), unique=True)  # FoodData Central fdc_id
    # INC-02 extensions: where the record comes from (traceability, rule 4)
    data_type: Mapped[str | None] = mapped_column(String(30))
    category: Mapped[str | None] = mapped_column(String(200))
    fdc_release: Mapped[str | None] = mapped_column(String(80))  # e.g. FoodData_Central_sr_legacy_food_csv_2018-04


class FoodPortion(Base):
    """A household measure from FDC (e.g. "1 cup, chopped" = 160 g). INC-02 extension."""

    __tablename__ = "food_portion"

    portion_id: Mapped[uuid_pk]
    food_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("food.food_id", ondelete="CASCADE"), index=True)
    seq: Mapped[int] = mapped_column(Integer, default=0)
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 3))
    label: Mapped[str] = mapped_column(String(200))
    gram_weight: Mapped[Decimal] = mapped_column(Numeric(10, 3))
    fdc_portion_id: Mapped[str | None] = mapped_column(String(40))


class FoodAlias(Base):
    """A curated name for an FDC food, e.g. Arabic or Egyptian names (INC-02 extension; curated by the team)."""

    __tablename__ = "food_alias"
    __table_args__ = (
        one_of("language", ALIAS_LANGUAGES),
        Index(
            "ix_food_alias_key_trgm", "alias_key", postgresql_using="gin", postgresql_ops={"alias_key": "gin_trgm_ops"}
        ),
    )

    alias_id: Mapped[uuid_pk]
    food_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("food.food_id", ondelete="CASCADE"), index=True)
    alias: Mapped[str] = mapped_column(String(200))
    alias_key: Mapped[str] = mapped_column(String(200), index=True)  # normalised for matching
    language: Mapped[str] = mapped_column(String(5))
    curator: Mapped[str | None] = mapped_column(String(200))
    source: Mapped[str | None] = mapped_column(Text)


class FoodNutrient(Base):
    __tablename__ = "food_nutrient"

    food_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("food.food_id", ondelete="CASCADE"), primary_key=True)
    nutrient_name: Mapped[str] = mapped_column(String(120), primary_key=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 4))
    unit: Mapped[str] = mapped_column(String(20))
    fdc_nutrient_id: Mapped[int | None] = mapped_column(Integer)  # INC-02: which FDC nutrient supplied the value


class CatalogueMeal(Base):
    __tablename__ = "catalogue_meal"

    catalogue_meal_id: Mapped[uuid_pk]
    slug: Mapped[str | None] = mapped_column(String(80), unique=True)  # INC-02: stable id from data/catalogue
    name: Mapped[str] = mapped_column(String(200))
    cuisine: Mapped[str | None] = mapped_column(String(100))
    # MVP extensions: traceable catalogue, ranking by preference and budget (FR28)
    curator: Mapped[str | None] = mapped_column(String(200))
    source: Mapped[str | None] = mapped_column(Text)
    reviewed: Mapped[bool] = mapped_column(Boolean, default=False)
    fixture: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")  # test-only meal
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
    # INC-02: the ingredient as the curator named it and the knowledge-graph entity it resolves to
    ingredient_name: Mapped[str | None] = mapped_column(String(200))
    kg_entity_id: Mapped[str | None] = mapped_column(String(80))
    seq: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


class Evidence(Base):
    __tablename__ = "evidence"

    evidence_id: Mapped[uuid_pk]
    source_name: Mapped[str] = mapped_column(String(200))
    passage_ref: Mapped[str] = mapped_column(Text)
