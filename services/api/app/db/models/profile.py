"""ERD-1 profile group: user, health_profile, allergy, health_condition, goal, preference, lab_result."""

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import Boolean, Date, ForeignKey, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, Timestamps, uuid_pk


class User(Timestamps, Base):
    __tablename__ = "user"

    user_id: Mapped[uuid_pk]
    name: Mapped[str] = mapped_column(String(200))
    email: Mapped[str] = mapped_column(String(320), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    date_of_birth: Mapped[date | None] = mapped_column(Date)  # unknown stays NULL, never a default
    gender: Mapped[str | None] = mapped_column(String(40))
    height_cm: Mapped[Decimal | None] = mapped_column(Numeric(5, 1))


class HealthProfile(Timestamps, Base):
    __tablename__ = "health_profile"

    profile_id: Mapped[uuid_pk]
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("user.user_id", ondelete="CASCADE"), unique=True)
    budget: Mapped[str | None] = mapped_column(String(100))
    location: Mapped[str | None] = mapped_column(String(200))


class Allergy(Timestamps, Base):
    __tablename__ = "allergy"

    allergy_id: Mapped[uuid_pk]
    profile_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("health_profile.profile_id", ondelete="CASCADE"), index=True
    )
    allergen: Mapped[str] = mapped_column(String(200))


class HealthCondition(Timestamps, Base):
    __tablename__ = "health_condition"

    condition_id: Mapped[uuid_pk]
    profile_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("health_profile.profile_id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(200))


class Goal(Timestamps, Base):
    __tablename__ = "goal"

    goal_id: Mapped[uuid_pk]
    profile_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("health_profile.profile_id", ondelete="CASCADE"), index=True
    )
    goal_type: Mapped[str] = mapped_column(String(100))
    target_value: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    effective_date: Mapped[date | None] = mapped_column(Date)


class Preference(Timestamps, Base):
    __tablename__ = "preference"

    preference_id: Mapped[uuid_pk]
    profile_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("health_profile.profile_id", ondelete="CASCADE"), index=True
    )
    type: Mapped[str] = mapped_column(String(100))
    value: Mapped[str] = mapped_column(Text)
    is_mandatory: Mapped[bool] = mapped_column(Boolean, default=False)  # mandatory rules block; others rank


class LabResult(Timestamps, Base):
    __tablename__ = "lab_result"

    lab_result_id: Mapped[uuid_pk]
    profile_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("health_profile.profile_id", ondelete="CASCADE"), index=True
    )
    test_name: Mapped[str] = mapped_column(String(200))
    value: Mapped[Decimal] = mapped_column(Numeric(14, 4))
    unit: Mapped[str] = mapped_column(String(40))  # units always explicit
    test_date: Mapped[date] = mapped_column(Date)
