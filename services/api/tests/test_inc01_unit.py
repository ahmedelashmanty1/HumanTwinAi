"""INC-01 unit tests that need no services: declared lists, schema rules, allergen matching, twin diff, statuses."""

import pytest
from pydantic import ValidationError

from app.kg.bridge import AllergenTable
from app.profile.schemas import DeclaredList, GoalIn, ProfileIn
from app.records.medications import KG_TO_STATUS, MESSAGES, readiness
from app.twin.service import diff


def test_declared_list_rules() -> None:
    assert DeclaredList(declared="unknown").items == []
    assert DeclaredList(declared="none").items == []
    assert DeclaredList(declared="listed", items=[" sesame ", "Sesame", "", "milk"]).items == ["sesame", "milk"]
    for bad in ({"declared": "listed", "items": []}, {"declared": "none", "items": ["milk"]}, {"declared": "maybe"}):
        with pytest.raises(ValidationError):
            DeclaredList.model_validate(bad)


def test_profile_fields_that_cannot_be_cleared() -> None:
    assert ProfileIn.model_validate({"date_of_birth": None}).date_of_birth is None  # back to unknown
    for field in ("name", "allergies", "weight_kg"):
        with pytest.raises(ValidationError):
            ProfileIn.model_validate({field: None})


def test_goal_target_needs_unit_and_later_date() -> None:
    with pytest.raises(ValidationError):
        GoalIn(goal_type="weight_loss", target_value=60)  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        GoalIn.model_validate({"goal_type": "weight_loss", "effective_date": "2027-01-02", "target_date": "2027-01-01"})


def test_allergen_table_uses_the_kg_alias_list() -> None:
    from app.core.config import get_settings

    table = AllergenTable(get_settings().kg_path)
    assert len(table.groups) == 9
    assert table.match("SESAME") == "sesame" and table.match("سمسم") == "sesame"
    assert table.match("peanuts") == "peanut" and table.match("tree nut") == "tree_nuts"
    assert table.match("kiwi") is None  # unsupported: stored and flagged (R10)


def test_every_kg_medication_status_is_mapped() -> None:
    assert set(KG_TO_STATUS.values()) <= set(MESSAGES)
    assert readiness("CONFIRMED") == "READY"
    assert readiness("NEEDS_PRODUCT") == readiness("UNRESOLVED") == readiness("NO_LABEL_COVERAGE") == "UNRESOLVED"
    assert readiness("ROUTE_OUT_OF_SCOPE") == "NOT_APPLICABLE"


def _snap(**over: object) -> dict[str, object]:
    base: dict[str, object] = {
        "person": {"date_of_birth": None, "sex": None, "height_cm": None, "weight_kg": None},
        "context": {"budget": None, "location": None},
        "allergies": {"declared": "unknown", "items": []},
        "conditions": {"declared": "unknown", "items": []},
        "preferences": {"like": [], "dislike": [], "dietary_rule": [], "cuisine": [], "availability": []},
        "goals": [],
        "labs": [],
        "medications": [],
    }
    return base | over


def test_diff_reads_like_a_change_list() -> None:
    old = _snap()
    new = _snap(
        person={"date_of_birth": None, "sex": "female", "height_cm": "165", "weight_kg": None},
        allergies={"declared": "listed", "items": [{"allergen": "milk", "kg_group": "milk", "status": "MATCHED"}]},
        preferences={"like": [], "dislike": [], "dietary_rule": ["halal"], "cuisine": [], "availability": []},
        medications=[{"name": "metformin", "start_date": None, "status": "NEEDS_PRODUCT"}],
    )
    changes = {(c["section"], c["change"], c["label"]) for c in diff(old, new)}
    assert changes == {
        ("person", "changed", "Sex"),
        ("person", "changed", "Height (cm)"),
        ("allergies", "changed", "Declared"),
        ("allergies", "added", "milk"),
        ("preferences", "added", "dietary_rule: halal"),
        ("medications", "added", "metformin"),
    }
    confirmed = _snap(medications=[{"name": "metformin", "start_date": None, "status": "CONFIRMED"}])
    assert [c["change"] for c in diff(new | {"medications": confirmed["medications"]}, new)] == ["changed"]
    assert diff(new, new) == []
