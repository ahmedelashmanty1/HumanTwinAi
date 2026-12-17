"""Fixed vocabularies, stored as text with CHECK constraints (easy to extend in a migration)."""

from sqlalchemy import CheckConstraint

CHECK_RESULTS = ("PASSED", "FAILED", "UNRESOLVED", "NOT_APPLICABLE", "ERROR")  # CLAUDE.md rule 1
RECOMMENDATION_STATUSES = (  # SRS Table 3-21
    "REQUESTED",
    "CANDIDATE",
    "RELEASED",
    "WITHHELD",
    "NEEDS_INFORMATION",
    "INCOMPLETE",
    "OUTDATED",
)
MEAL_SOURCES = ("manual", "photo")
CONFIRMATION_STATUSES = ("draft", "predicted", "confirmed", "rejected")
ADHERENCE = ("followed", "partly", "declined")
REVIEW_DECISIONS = ("approve", "revise", "reject")
SHARING_STATUSES = ("active", "revoked")
JOB_STATUSES = ("queued", "started", "finished", "failed", "timeout")
SAFETY_CHECK_TYPES = ("foods_known", "allergies", "medicines", "clinical_limits", "twin_version")
AGENT_ROLES = (
    "coordinator",
    "nutrition_planner",
    "clinical_safety_checker",
    "lifestyle_advisor",
    "preference_culture_advisor",
    "final_validator",
)
SIMULATION_KINDS = ("day_effect", "weight_trajectory", "glycemic_load")


def one_of(column: str, values: tuple[str, ...], name: str | None = None) -> CheckConstraint:
    quoted = ", ".join(f"'{v}'" for v in values)
    return CheckConstraint(f"{column} IN ({quoted})", name=name or f"{column}_allowed")
