"""Estimated energy for a recorded exercise (FR12): always a separate, labelled estimate, never an observation.

kcal = MET x body weight (kg) x hours. The Compendium defines one MET as 1 kcal/kg/hour, so this is the total energy of
that time, resting energy included. Its adult values are for ages 19 to 59; outside that range nothing is estimated.
"""

import csv
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path

from app.core.config import get_settings
from app.safety.dri import age_on

FILE = "activity_met.csv"
LIMIT = "The source's values are group averages, not made for one person: your real number can differ."


@dataclass(frozen=True)
class Activity:
    key: str
    label: str
    code: str
    met: float
    description: str
    age_min: int
    age_max: int
    report: str
    doi: str
    url: str

    @property
    def source(self) -> dict[str, str]:
        return {"name": f"{self.report}, code {self.code} (doi:{self.doi})", "url": self.url}


@dataclass(frozen=True)
class Estimate:
    kcal: float | None
    method: str  # how it was made, or why there is none
    source: dict[str, str] | None = None


def load(folder: Path) -> dict[str, Activity]:
    with (folder / FILE).open(encoding="utf-8", newline="") as f:
        return {
            r["key"]: Activity(
                r["key"], r["label"], r["code"], float(r["met"]), r["description"], int(r["age_min"]),
                int(r["age_max"]), r["report"], r["doi"], r["verified_at"],
            )
            for r in csv.DictReader(f)
        }  # fmt: skip


@lru_cache
def get_activities() -> dict[str, Activity]:
    return load(get_settings().science_data_dir)


def estimate(exercise: str, minutes: float, weight_kg: float | None, born: date | None, day: date) -> Estimate:
    a = get_activities().get(exercise)
    if a is None:
        return Estimate(None, "Energy not estimated: there is no published value on file for this exercise.")
    age = age_on(born, day)
    if age is None:
        return Estimate(None, "Energy not estimated: your date of birth is not filled in.")
    if not a.age_min <= age <= a.age_max:
        return Estimate(None, f"Energy not estimated: the published values are for ages {a.age_min} to {a.age_max}.")
    if weight_kg is None:
        return Estimate(None, "Energy not estimated: your weight is not recorded.")
    method = (
        f"Estimate, not measured: {a.met:g} MET ({a.description}) x {weight_kg:g} kg x {minutes:g} min / 60. "
        f"Includes the energy of resting. {LIMIT}"
    )
    return Estimate(round(a.met * weight_kg * minutes / 60), method, a.source)
