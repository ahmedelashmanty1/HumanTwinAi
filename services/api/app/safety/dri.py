"""Dietary Reference Intake values from data/science (every row names its report, edition, table and where it was read).

A value that is not in the files is unknown: nothing here fills a gap with a guess.
"""

import csv
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any

VALUES_FILE = "dri_reference_values.csv"
EER_FILE = "dri_eer_adults.csv"
EER_MIN_AGE = 19


@dataclass(frozen=True)
class Reference:
    nutrient: str
    kind: str  # CDRR, AI, RDA, AMDR, AI_DENSITY
    sex: str  # male, female, any
    age_min: int
    age_max: int | None
    lower: float | None
    upper: float | None
    unit: str
    report: str
    table: str
    url: str

    def source(self) -> dict[str, str]:
        return {"name": f"{self.report}, {self.kind} ({self.table})", "url": self.url}

    def covers(self, age: int) -> bool:
        return self.age_min <= age and (self.age_max is None or age <= self.age_max)


@dataclass(frozen=True)
class EnergyEquation:
    sex: str
    activity: str
    intercept: float
    age: float
    height_cm: float
    weight_kg: float
    report: str
    table: str
    url: str

    def kcal(self, age: int, height_cm: float, weight_kg: float) -> float:
        return self.intercept + self.age * age + self.height_cm * height_cm + self.weight_kg * weight_kg

    def source(self) -> dict[str, str]:
        return {"name": f"{self.report}, {self.table}", "url": self.url}


@dataclass(frozen=True)
class Dri:
    values: tuple[Reference, ...]
    equations: tuple[EnergyEquation, ...]

    def find(self, nutrient: str, kind: str, age: int | None, sex: str | None) -> Reference | None:
        """The row for this person, or None. Without a recorded male/female sex a row is used only when both agree."""
        if age is None:
            return None
        rows = [r for r in self.values if r.nutrient == nutrient and r.kind == kind and r.covers(age)]
        for r in rows:
            if r.sex in ("any", sex):
                return r
        limits = {(r.lower, r.upper) for r in rows}
        both = {r.sex for r in rows} == {"male", "female"}
        return rows[0] if both and len(limits) == 1 else None

    def highest_energy_need(
        self, age: int | None, sex: str | None, height_cm: float | None, weight_kg: float | None
    ) -> tuple[float, EnergyEquation] | None:
        """The largest Estimated Energy Requirement over every activity level (one recorded day is not a usual
        level), and over both equations when sex is not recorded as male or female. Adults only."""
        if age is None or age < EER_MIN_AGE or height_cm is None or weight_kg is None:
            return None
        usable = [e for e in self.equations if sex not in ("male", "female") or e.sex == sex]
        return max(((e.kcal(age, height_cm, weight_kg), e) for e in usable), key=lambda x: x[0])

    def energy_need_range(
        self, age: int | None, sex: str | None, height_cm: float | None, weight_kg: float | None, level: str | None
    ) -> tuple[float, float, EnergyEquation] | None:
        """Lowest and highest Estimated Energy Requirement for this person at one activity level, or over all levels
        when none is recorded; over both equations when sex is not recorded as male or female. Adults only."""
        if age is None or age < EER_MIN_AGE or height_cm is None or weight_kg is None:
            return None
        usable = [
            e for e in self.equations
            if (sex not in ("male", "female") or e.sex == sex) and (level is None or e.activity == level)
        ]  # fmt: skip
        if not usable:
            return None
        needs = [e.kcal(age, height_cm, weight_kg) for e in usable]
        return min(needs), max(needs), usable[0]


def _num(raw: str) -> float | None:
    return float(raw) if raw.strip() else None


def load(folder: Path) -> Dri:
    with (folder / VALUES_FILE).open(encoding="utf-8", newline="") as f:
        values = tuple(
            Reference(
                r["nutrient"], r["kind"], r["sex"], int(r["age_min"]), int(r["age_max"]) if r["age_max"] else None,
                _num(r["lower"]), _num(r["upper"]), r["unit"], r["report"], r["table"], r["verified_at"],
            )
            for r in csv.DictReader(f)
        )  # fmt: skip
    with (folder / EER_FILE).open(encoding="utf-8", newline="") as f:
        equations = tuple(
            EnergyEquation(
                r["sex"], r["activity"], float(r["intercept"]), float(r["age_coef"]), float(r["height_cm_coef"]),
                float(r["weight_kg_coef"]), r["report"], r["table"], r["verified_at"],
            )
            for r in csv.DictReader(f)
        )  # fmt: skip
    return Dri(values, equations)


@lru_cache
def get_dri() -> Dri:
    from app.core.config import get_settings

    return load(get_settings().science_data_dir)


def age_on(date_of_birth: Any, day: date) -> int | None:
    if not date_of_birth:
        return None
    born = date.fromisoformat(str(date_of_birth)[:10])
    return day.year - born.year - ((day.month, day.day) < (born.month, born.day))
