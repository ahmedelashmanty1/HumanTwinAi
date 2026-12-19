"""Role interfaces of C5/C6 (SDD 3.4.8). Arrangement A0 implements all of them with fixed rules (roles.py).

A1-A4 may later replace a planner or an advisor. IClinicalSafetyChecker, IFinalValidator and IStateVersionGuard stay
rule-based in every arrangement: they never call a language model.
"""

import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any, Protocol

from sqlalchemy.ext.asyncio import AsyncSession

from app.nutrition.calculator import Total
from app.safety.checks import Check, Verdict


@dataclass(frozen=True)
class CandidateItem:
    name: str
    grams: Decimal
    food_id: uuid.UUID
    fdc_id: str
    fdc_name: str
    category: str | None
    kg_id: str | None
    kg_name: str | None
    contains: tuple[tuple[str, str], ...] = ()  # (graph id, name)
    aliases: tuple[str, ...] = ()

    @property
    def names(self) -> tuple[str, ...]:
        """Every name a preference or a dietary rule may refer to."""
        return tuple(n for n in (self.name, self.kg_name, *(c[1] for c in self.contains), *self.aliases) if n)


@dataclass(frozen=True)
class Candidate:
    meal_id: uuid.UUID
    slug: str
    name: str
    name_ar: str | None
    cuisine: str | None
    meal_types: tuple[str, ...]
    tags: tuple[str, ...]
    cost_level: str | None
    reviewed: bool
    source: str | None
    items: tuple[CandidateItem, ...]
    totals: Mapping[str, Total]


@dataclass(frozen=True)
class Context:
    """Everything one request reads. All of it belongs to one twin version."""

    user_id: uuid.UUID
    state_id: uuid.UUID
    version: int
    snapshot: Mapping[str, Any]
    local_date: date
    meal_type: str | None
    today: Mapping[str, Total]
    today_meals: int
    rejected: frozenset[uuid.UUID] = frozenset()  # rejected by a dietitian
    offered: frozenset[uuid.UUID] = frozenset()  # already shown in this "another option" chain
    recent: frozenset[uuid.UUID] = frozenset()  # suggested in the last days
    lifestyle_records: Mapping[str, int] = field(default_factory=dict)


@dataclass
class CheckRun:
    checks: list[Check]
    timing: list[dict[str, Any]] = field(default_factory=list)


@dataclass(frozen=True)
class Excluded:
    candidate: Candidate
    outcome: str  # RULE_EXCLUDED, REJECTED, RANKED_OUT, BLOCKED, NOT_CLEARED
    reason: str


@dataclass(frozen=True)
class Reason:
    """One sentence and the recorded input, calculation or source it rests on (FR23)."""

    text: str
    basis: str

    def as_dict(self) -> dict[str, str]:
        return {"text": self.text, "basis": self.basis}


@dataclass(frozen=True)
class Ranked:
    candidate: Candidate
    score: float
    reasons: tuple[Reason, ...]


class INutritionPlanner(Protocol):
    async def candidates(self, db: AsyncSession) -> list[Candidate]: ...


class IClinicalSafetyChecker(Protocol):
    def allergy_conflict(self, candidate: Candidate, ctx: Context) -> Check | None: ...

    def check(self, candidate: Candidate, ctx: Context) -> CheckRun: ...


class ILifestyleAdvisor(Protocol):
    def context(self, ctx: Context) -> dict[str, Any]: ...


class IPreferenceCultureAdvisor(Protocol):
    def unusable_rules(self, ctx: Context, candidates: Sequence[Candidate]) -> list[str]: ...

    def exclude(self, candidates: Sequence[Candidate], ctx: Context) -> tuple[list[Candidate], list[Excluded]]: ...

    def rank(self, candidates: Sequence[Candidate], ctx: Context) -> list[Ranked]: ...


class IFinalValidator(Protocol):
    def validate(self, candidate: Candidate, ctx: Context) -> tuple[CheckRun, Verdict]: ...


class IStateVersionGuard(Protocol):
    async def check(self, db: AsyncSession, ctx: Context) -> Check: ...


class IKnowledgeEvidenceService(Protocol):
    @property
    def version(self) -> dict[str, Any]: ...

    def ask(self, payload: Mapping[str, Any]) -> tuple[dict[str, Any] | None, str | None]: ...

    def name_studies(
        self, items: Sequence[Any], meds: Sequence[Mapping[str, Any]]
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]: ...
