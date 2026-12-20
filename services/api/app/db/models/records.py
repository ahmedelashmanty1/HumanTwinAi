"""ERD-1 meals, daily records and medication groups, with the MVP history/idempotency extensions."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, Timestamps, uuid_pk
from app.db.models.enums import (
    ANALYSIS_STATUSES,
    CONFIRMATION_STATUSES,
    DAILY_RECORD_TYPES,
    MEAL_SOURCES,
    MEAL_TYPES,
    MEDICATION_MATCH,
    MEDICATION_ROUTES,
    one_of,
)


class Meal(Timestamps, Base):
    __tablename__ = "meal"
    __table_args__ = (
        one_of("source", MEAL_SOURCES),
        one_of("confirmation_status", CONFIRMATION_STATUSES),
        one_of("meal_type", MEAL_TYPES),
        UniqueConstraint("user_id", "client_request_id", name="uq_meal_user_client_request"),
    )

    meal_id: Mapped[uuid_pk]
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("user.user_id", ondelete="CASCADE"), index=True)
    meal_time: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    entry_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    source: Mapped[str] = mapped_column(String(20))
    confirmation_status: Mapped[str] = mapped_column(String(20), default="draft")
    # MVP extensions
    photo_key: Mapped[str | None] = mapped_column(String(300))  # object-storage key; photo never in PostgreSQL
    client_request_id: Mapped[str | None] = mapped_column(String(128))
    replaced_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("meal.meal_id"))
    # INC-02
    meal_type: Mapped[str | None] = mapped_column(String(20))
    local_date: Mapped[date | None] = mapped_column(Date, index=True)  # the day in the user's own time zone
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # deletion keeps the record


class FoodItem(Timestamps, Base):
    __tablename__ = "food_item"
    __table_args__ = (one_of("confirmation_status", CONFIRMATION_STATUSES),)

    food_item_id: Mapped[uuid_pk]
    meal_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("meal.meal_id", ondelete="CASCADE"), index=True)
    food_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("food.food_id"))  # NULL until matched
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    unit: Mapped[str | None] = mapped_column(String(40))
    estimated_grams: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    confirmed_grams: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    confidence_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 4))
    confirmation_status: Mapped[str] = mapped_column(String(20), default="predicted")
    seq: Mapped[int] = mapped_column(Integer, default=0, server_default="0")  # INC-02: order within the meal


class DailyRecord(Timestamps, Base):
    __tablename__ = "daily_record"
    __table_args__ = (
        one_of("confirmation_status", CONFIRMATION_STATUSES),
        one_of("record_type", DAILY_RECORD_TYPES),
        Index("ix_daily_record_user_day", "user_id", "local_date"),
        Index(  # one device event counts once (FR38); corrected versions keep the id
            "uq_daily_record_external",
            "user_id",
            "source",
            "external_id",
            unique=True,
            postgresql_where=text("external_id IS NOT NULL AND replaced_by IS NULL"),
        ),
    )

    record_id: Mapped[uuid_pk]
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("user.user_id", ondelete="CASCADE"), index=True)
    record_type: Mapped[str] = mapped_column(String(40))  # activity, exercise, steps, sleep, weight, ...
    value: Mapped[Decimal | None] = mapped_column(Numeric(14, 4))
    unit: Mapped[str | None] = mapped_column(String(40))
    event_time: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    entry_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    source: Mapped[str] = mapped_column(String(40), default="manual")
    confirmation_status: Mapped[str] = mapped_column(String(20), default="confirmed")
    is_estimated: Mapped[bool] = mapped_column(Boolean, default=False)
    estimation_method: Mapped[str | None] = mapped_column(Text)
    replaced_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("daily_record.record_id"))  # MVP ext.
    # INC-05
    label: Mapped[str | None] = mapped_column(String(100))  # exercise, symptom or routine name; activity level
    end_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # sleep and timed exercise
    local_date: Mapped[date | None] = mapped_column(Date)  # the day it counts on; a night counts on the wake-up day
    parent_id: Mapped[uuid.UUID | None] = mapped_column(  # an estimate points to the record it was made from
        ForeignKey("daily_record.record_id", ondelete="CASCADE")
    )
    detail: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # deletion keeps the record
    external_id: Mapped[str | None] = mapped_column(String(200))  # the phone's id of an imported record (FR38)


class Drug(Base):
    __tablename__ = "drug"

    # RxNorm id in the ERD; the MVP stores the KG drug id until RxNorm is loaded.
    drug_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    standard_name: Mapped[str] = mapped_column(String(200))


class Medication(Timestamps, Base):
    __tablename__ = "medication"
    __table_args__ = (one_of("matching_status", MEDICATION_MATCH), one_of("route", MEDICATION_ROUTES))

    medication_id: Mapped[uuid_pk]
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("user.user_id", ondelete="CASCADE"), index=True)
    drug_id: Mapped[str | None] = mapped_column(ForeignKey("drug.drug_id"))  # NULL until matched
    drug_name: Mapped[str] = mapped_column(String(200))
    formulation: Mapped[str | None] = mapped_column(String(200))
    strength: Mapped[str | None] = mapped_column(String(100))
    schedule: Mapped[str | None] = mapped_column(Text)
    food_instructions: Mapped[str | None] = mapped_column(Text)
    start_date: Mapped[date | None] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    matching_status: Mapped[str] = mapped_column(String(40), default="UNRESOLVED")
    entry_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    source: Mapped[str] = mapped_column(String(40), default="manual")
    # MVP extensions: exact product (KG rule R6) and history (FR17)
    product_set_id: Mapped[str | None] = mapped_column(String(100))
    product_title: Mapped[str | None] = mapped_column(Text)
    replaced_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("medication.medication_id"))
    route: Mapped[str] = mapped_column(String(20), default="oral", server_default="oral")  # INC-01 ext. (R12)


class MealAnalysis(Base):
    """INC-03: one photo analysis of a draft meal: model identity, raw reply, candidates and the user's decisions.

    NFR11: every analysis records the analyzer, model id and version and the prompt version it used. The photo itself
    stays in object storage (meal.photo_key); only food names and numbers are stored here.
    """

    __tablename__ = "meal_analysis"
    __table_args__ = (one_of("status", ANALYSIS_STATUSES),)

    analysis_id: Mapped[uuid_pk]
    meal_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("meal.meal_id", ondelete="CASCADE"), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("user.user_id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="queued")
    reason: Mapped[str | None] = mapped_column(String(40))  # quality code, timeout, unavailable, no_food …
    message: Mapped[str | None] = mapped_column(Text)
    quality: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    analyzer: Mapped[str | None] = mapped_column(String(20))
    model_id: Mapped[str | None] = mapped_column(String(100))
    model_version: Mapped[str | None] = mapped_column(String(100))
    prompt_version: Mapped[str | None] = mapped_column(String(40))
    dish: Mapped[str | None] = mapped_column(String(80))  # the model's dish name, a prediction
    raw_reply: Mapped[str | None] = mapped_column(Text)
    candidates: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB)
    decisions: Mapped[dict[str, Any] | None] = mapped_column(JSONB)  # what the user accepted / rejected at Confirm
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    usage: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
