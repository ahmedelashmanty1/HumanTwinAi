"""INC-01 API tests against the real services: auth, two-account ownership, profile, allergies, goals, labs,
medications with the KG product picker, twin versions and idempotent retries.

Every endpoint is covered for: happy path, validation error, auth failure, ownership violation and idempotent
retry (docs/plan/10_TESTING_QUALITY_SECURITY.md). Skipped when PostgreSQL/Redis are not reachable.
"""

import os
import subprocess
import sys
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.helpers import PASSWORD, clear_rate_limits, key, register, services_up

pytestmark = pytest.mark.integration

if not services_up():
    pytest.skip("PostgreSQL/Redis not reachable (start them with docker compose)", allow_module_level=True)

API_DIR = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def client() -> Iterator[TestClient]:
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=API_DIR, check=True, env=os.environ.copy())
    from app.main import create_app

    clear_rate_limits()
    with TestClient(create_app()) as c:
        yield c
    clear_rate_limits()


@pytest.fixture(autouse=True)
def _fresh_limits() -> Iterator[None]:
    clear_rate_limits()
    yield
    clear_rate_limits()


def profile(client: TestClient, user: dict[str, Any]) -> dict[str, Any]:
    r = client.get("/api/v1/profile", headers=user["headers"])
    assert r.status_code == 200, r.text
    body: dict[str, Any] = r.json()
    return body


def versions(client: TestClient, user: dict[str, Any]) -> list[dict[str, Any]]:
    r = client.get("/api/v1/twin/versions", headers=user["headers"])
    assert r.status_code == 200, r.text
    body: list[dict[str, Any]] = r.json()
    return body


def metformin_product(client: TestClient, user: dict[str, Any]) -> str:
    r = client.get("/api/v1/medications/lookup", params={"name": "metformin"}, headers=user["headers"])
    assert r.status_code == 200, r.text
    set_id: str = r.json()["products"][0]["set_id"]
    return set_id


# ---- Auth (FR01, UC01) -------------------------------------------------------------------------------------------


def test_register_login_me_and_bad_credentials(client: TestClient) -> None:
    me = register(client, "Mona")
    assert me["user"]["role"] == "user" and me["token_type"] == "bearer" and me["expires_in"] == 15 * 60
    assert client.get("/api/v1/auth/me", headers=me["headers"]).json()["email"] == me["email"]

    ok = client.post("/api/v1/auth/login", json={"email": me["email"].upper(), "password": PASSWORD})
    assert ok.status_code == 200 and ok.json()["user"]["user_id"] == me["user"]["user_id"]

    wrong = client.post("/api/v1/auth/login", json={"email": me["email"], "password": "not the password"})
    unknown = client.post("/api/v1/auth/login", json={"email": "nobody@example.com", "password": PASSWORD})
    for r in (wrong, unknown):  # same answer: never reveals whether the email exists
        assert r.status_code == 401
        assert r.json()["code"] == "invalid_credentials" and r.json()["message"] == "Email or password is not correct."


def test_register_validation_and_duplicate(client: TestClient) -> None:
    short = client.post("/api/v1/auth/register", json={"name": "A", "email": "a@example.com", "password": "short"})
    assert short.status_code == 422 and short.json()["field"] == "password"
    bad = client.post("/api/v1/auth/register", json={"name": "A", "email": "not-an-email", "password": PASSWORD})
    assert bad.status_code == 422 and bad.json()["field"] == "email"
    me = register(client)
    again = client.post("/api/v1/auth/register", json={"name": "B", "email": me["email"], "password": PASSWORD})
    assert again.status_code == 409 and again.json()["code"] == "email_taken"


def test_protected_endpoints_need_a_valid_token(client: TestClient) -> None:
    for path in ("/api/v1/auth/me", "/api/v1/profile", "/api/v1/twin", "/api/v1/medications"):
        assert client.get(path).status_code == 401
        r = client.get(path, headers={"Authorization": "Bearer not.a.token"})
        assert r.status_code == 401 and r.json()["code"] == "unauthorized"


def test_sign_out_rejects_later_requests(client: TestClient) -> None:
    me = register(client)
    assert client.post("/api/v1/auth/logout", headers=me["headers"]).status_code == 204
    assert client.get("/api/v1/profile", headers=me["headers"]).status_code == 401  # access token dead at once
    r = client.post("/api/v1/auth/refresh", json={"refresh_token": me["refresh_token"]})
    assert r.status_code == 401  # and so is the refresh token


def test_refresh_rotates_and_reuse_signs_out_everywhere(client: TestClient) -> None:
    me = register(client)
    first = client.post("/api/v1/auth/refresh", json={"refresh_token": me["refresh_token"]})
    assert first.status_code == 200
    new = first.json()
    assert new["refresh_token"] != me["refresh_token"]
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {new['access_token']}"}).status_code == 200
    # The old refresh token is used again: treated as stolen, every session of this account closes.
    reuse = client.post("/api/v1/auth/refresh", json={"refresh_token": me["refresh_token"]})
    assert reuse.status_code == 401
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": new["refresh_token"]}).status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {new['access_token']}"}).status_code == 401


def test_rate_limits(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core.config import get_settings

    me = register(client)
    clear_rate_limits()
    monkeypatch.setattr(get_settings(), "login_failures_per_email", 3)
    for _ in range(3):
        assert (
            client.post("/api/v1/auth/login", json={"email": me["email"], "password": "wrong-pass"}).status_code == 401
        )
    locked = client.post("/api/v1/auth/login", json={"email": me["email"], "password": PASSWORD})
    assert locked.status_code == 429 and locked.json()["code"] == "rate_limited"

    clear_rate_limits()
    monkeypatch.setattr(get_settings(), "auth_rate_limit_per_minute", 2)
    codes = [client.post("/api/v1/auth/refresh", json={"refresh_token": "x" * 40}).status_code for _ in range(3)]
    assert codes == [401, 401, 429]


# ---- Profile, allergies, conditions, preferences (FR02-FR05, UC02, UC03) ----------------------------------------


def test_new_profile_is_unknown_not_zero(client: TestClient) -> None:
    me = register(client)
    p = profile(client, me)
    assert p["allergies_declared"] == "unknown" and p["allergies"] == []
    assert p["conditions_declared"] == "unknown"
    assert p["date_of_birth"] is None and p["height_cm"] is None and p["weight"] is None
    assert set(p["unknown"]) >= {"date_of_birth", "sex", "height_cm", "weight_kg", "allergies", "conditions", "goal"}
    assert p["twin"]["current_version"] == 0
    assert versions(client, me) == []


def test_allergies_none_vs_unknown_and_kg_matching(client: TestClient) -> None:
    me = register(client)
    r = client.put("/api/v1/profile", headers=me["headers"], json={"allergies": {"declared": "none"}})
    assert r.status_code == 200 and r.json()["twin_version"] == 1
    assert r.json()["profile"]["allergies_declared"] == "none"

    r = client.put(
        "/api/v1/profile",
        headers=me["headers"],
        json={"allergies": {"declared": "listed", "items": ["sesame", " Peanut ", "kiwi", "SESAME"]}},
    )
    assert r.json()["twin_version"] == 2
    items = {a["allergen"]: a for a in r.json()["profile"]["allergies"]}
    assert set(items) == {"sesame", "Peanut", "kiwi"}  # trimmed, duplicates dropped
    assert (items["sesame"]["kg_group"], items["sesame"]["match_status"]) == ("sesame", "MATCHED")
    assert (items["Peanut"]["kg_group"], items["Peanut"]["checkable"]) == ("peanut", True)
    assert items["kiwi"]["match_status"] == "UNSUPPORTED" and items["kiwi"]["checkable"] is False  # R10

    r = client.put("/api/v1/profile", headers=me["headers"], json={"allergies": {"declared": "unknown"}})
    assert r.json()["profile"]["allergies_declared"] == "unknown" and r.json()["profile"]["allergies"] == []


def test_profile_validation_errors(client: TestClient) -> None:
    me = register(client)
    cases = [
        ({"allergies": {"declared": "listed", "items": []}}, "allergies"),
        ({"allergies": {"declared": "none", "items": ["milk"]}}, "allergies"),
        ({"height_cm": 10}, "height_cm"),
        ({"date_of_birth": "2999-01-01"}, "date_of_birth"),
        ({"sex": "unknown-value"}, "sex"),
        ({"name": None}, None),
    ]
    for body, field in cases:
        r = client.put("/api/v1/profile", headers=me["headers"], json=body)
        assert r.status_code == 422, body
        assert r.json()["code"] == "validation_error"
        if field:
            assert r.json()["field"] == field, (body, r.json())
    assert versions(client, me) == []


def test_one_save_one_version_and_replay_makes_none(client: TestClient) -> None:
    me = register(client)
    body = {
        "date_of_birth": "1995-04-12",
        "sex": "female",
        "height_cm": 165.5,
        "weight_kg": 70.2,
        "allergies": {"declared": "listed", "items": ["milk"]},
        "conditions": {"declared": "listed", "items": ["Type 2 diabetes"]},
        "preferences": {"dietary_rule": ["halal"], "like": ["koshari"], "dislike": ["okra"]},
        "budget": "medium",
        "location": "Alexandria",
    }
    first = client.put("/api/v1/profile", headers=me["headers"], json=body)
    assert first.status_code == 200 and first.json()["twin_version"] == 1
    p = first.json()["profile"]
    assert p["weight"]["value_kg"] == 70.2 and p["height_cm"] == 165.5 and p["sex"] == "female"
    assert p["preferences"]["dietary_rule"][0]["is_mandatory"] is True  # mandatory rule, kept apart
    assert p["preferences"]["like"][0]["is_mandatory"] is False
    assert "goal" in p["unknown"] and "weight_kg" not in p["unknown"]

    replay = client.put("/api/v1/profile", headers=me["headers"], json=body)
    assert replay.status_code == 200 and replay.json()["twin_version"] is None  # FR17: no second version
    v = versions(client, me)
    assert [x["version"] for x in v] == [1]
    assert {s["record_type"] for s in v[0]["sources"]} >= {"user", "daily_record", "allergy", "preference"}
    labels = {(c["section"], c["label"]) for c in v[0]["changes"]}
    assert ("allergies", "milk") in labels and ("person", "Weight (kg)") in labels


def test_removed_items_keep_history(client: TestClient) -> None:
    me = register(client)
    client.put(
        "/api/v1/profile", headers=me["headers"], json={"conditions": {"declared": "listed", "items": ["a", "b"]}}
    )
    r = client.put(
        "/api/v1/profile", headers=me["headers"], json={"conditions": {"declared": "listed", "items": ["b"]}}
    )
    assert r.json()["twin_version"] == 2
    latest = versions(client, me)[0]
    assert {"section": "conditions", "change": "removed", "label": "a", "before": "a", "after": None} in latest[
        "changes"
    ]
    old = client.get("/api/v1/twin/versions/1", headers=me["headers"]).json()
    assert old["snapshot"]["conditions"]["items"] == ["a", "b"]  # the old version is unchanged


# ---- Goals and labs (FR02, FR04) with idempotency (CI02) ---------------------------------------------------------


def test_goal_idempotency_revision_and_end(client: TestClient) -> None:
    me = register(client)
    goal = {"goal_type": "weight_loss", "target_value": 65, "target_unit": "kg", "target_date": "2030-06-01"}
    assert client.post("/api/v1/profile/goals", headers=me["headers"], json=goal).status_code == 400  # no key

    k = key()
    first = client.post("/api/v1/profile/goals", headers=me["headers"] | k, json=goal)
    assert first.status_code == 201 and first.json()["twin_version"] == 1
    retry = client.post("/api/v1/profile/goals", headers=me["headers"] | k, json=goal)
    assert retry.status_code == 201 and retry.json() == first.json()  # the first response, nothing new
    assert len(profile(client, me)["goals"]) == 1 and len(versions(client, me)) == 1
    clash = client.post("/api/v1/profile/goals", headers=me["headers"] | k, json=goal | {"target_value": 60})
    assert clash.status_code == 409 and clash.json()["code"] == "idempotency_key_reused"

    bad = client.post(
        "/api/v1/profile/goals", headers=me["headers"] | key(), json={"goal_type": "weight_loss", "target_value": 60}
    )
    assert bad.status_code == 422  # a target value needs its unit

    gid = first.json()["goal"]["goal_id"]
    revised = client.put(f"/api/v1/profile/goals/{gid}", headers=me["headers"], json=goal | {"target_value": 62})
    assert revised.status_code == 200 and revised.json()["twin_version"] == 2
    assert revised.json()["goal"]["goal_id"] != gid and revised.json()["goal"]["target_value"] == 62
    assert client.put(f"/api/v1/profile/goals/{gid}", headers=me["headers"], json=goal).status_code == 404  # ended

    new_id = revised.json()["goal"]["goal_id"]
    ended = client.delete(f"/api/v1/profile/goals/{new_id}", headers=me["headers"])
    assert ended.status_code == 200 and ended.json()["twin_version"] == 3 and ended.json()["profile"]["goals"] == []


def test_lab_add_correct_and_validation(client: TestClient) -> None:
    me = register(client)
    lab = {"test_name": "HbA1c", "value": 6.4, "unit": "%", "test_date": "2026-11-01"}
    r = client.post("/api/v1/profile/labs", headers=me["headers"] | key(), json=lab)
    assert r.status_code == 201 and r.json()["lab"]["value"] == 6.4
    lid = r.json()["lab"]["lab_result_id"]
    fixed = client.put(f"/api/v1/profile/labs/{lid}", headers=me["headers"], json=lab | {"value": 6.1})
    assert fixed.status_code == 200 and fixed.json()["twin_version"] == 2
    assert [x["value"] for x in fixed.json()["profile"]["labs"]] == [6.1]
    again = client.put(f"/api/v1/profile/labs/{lid}", headers=me["headers"], json=lab)
    assert again.status_code == 404  # the old row was replaced; edit the newest
    for body in (lab | {"unit": ""}, lab | {"test_date": "2999-01-01"}, {k: v for k, v in lab.items() if k != "unit"}):
        assert client.post("/api/v1/profile/labs", headers=me["headers"] | key(), json=body).status_code == 422


# ---- Medications (FR13, UC09, UC10) -------------------------------------------------------------------------------


def test_metformin_without_product_is_unresolved(client: TestClient) -> None:
    me = register(client)
    look = client.get("/api/v1/medications/lookup", params={"name": "metformin"}, headers=me["headers"]).json()
    assert look["matching_status"] == "NEEDS_PRODUCT" and look["interaction_check"] == "UNRESOLVED"
    assert look["drug"]["name"].lower() == "metformin" and len(look["products"]) >= 1
    assert all(p["source_url"].startswith("https://dailymed.nlm.nih.gov/") for p in look["products"])

    r = client.post("/api/v1/medications", headers=me["headers"] | key(), json={"name": "metformin"})
    assert r.status_code == 201
    med = r.json()["medication"]
    assert med["matching_status"] == "NEEDS_PRODUCT" and med["interaction_check"] == "UNRESOLVED"
    assert "R6" in med["message"] and med["product"] is None and med["label"] is None


def test_metformin_with_product_is_confirmed_with_label_source(client: TestClient) -> None:
    me = register(client)
    set_id = metformin_product(client, me)
    body = {"name": "Metformin", "product_set_id": set_id, "strength": "500 mg", "schedule": "twice daily"}
    r = client.post("/api/v1/medications", headers=me["headers"] | key(), json=body)
    assert r.status_code == 201, r.text
    med = r.json()["medication"]
    assert med["matching_status"] == "CONFIRMED" and med["interaction_check"] == "READY"
    assert med["schedule"] == "twice daily"  # stored exactly as entered (NFR04)
    assert med["product"]["set_id"] == set_id and med["product"]["manufacturer"]
    statements = med["label"]["statements"]
    assert statements, "label timing text expected for this product"
    assert all(s["source_url"].endswith(set_id) and s["text"] for s in statements)  # R7: source text + DailyMed
    assert "not a schedule" in med["label"]["note"]

    detail = client.get(f"/api/v1/medications/{med['medication_id']}", headers=me["headers"]).json()
    assert detail["label"]["statements"] == statements


def test_medication_edge_cases(client: TestClient) -> None:
    me = register(client)
    warfarin = client.get("/api/v1/medications/lookup", params={"name": "warfarin"}, headers=me["headers"]).json()
    wrong = client.post(
        "/api/v1/medications",
        headers=me["headers"] | key(),
        json={"name": "metformin", "product_set_id": warfarin["products"][0]["set_id"]},
    )
    assert wrong.status_code == 422 and wrong.json()["code"] == "product_not_for_medicine"  # R11

    unknown = client.post("/api/v1/medications", headers=me["headers"] | key(), json={"name": "zzqx-unknown"})
    assert unknown.json()["medication"]["matching_status"] == "UNRESOLVED"  # R8: kept, not guessed
    assert unknown.json()["medication"]["drug"] is None

    topical = client.post(
        "/api/v1/medications", headers=me["headers"] | key(), json={"name": "metformin", "route": "topical"}
    )
    assert topical.json()["medication"]["matching_status"] == "ROUTE_OUT_OF_SCOPE"  # R12
    assert topical.json()["medication"]["interaction_check"] == "NOT_APPLICABLE"

    bad = client.post(
        "/api/v1/medications",
        headers=me["headers"] | key(),
        json={"name": "metformin", "start_date": "2026-05-01", "end_date": "2026-01-01"},
    )
    assert bad.status_code == 422
    assert client.post("/api/v1/medications", headers=me["headers"], json={"name": "metformin"}).status_code == 400


def test_choose_product_later_keeps_history(client: TestClient) -> None:
    me = register(client)
    k = key()
    r = client.post("/api/v1/medications", headers=me["headers"] | k, json={"name": "metformin"})
    retry = client.post("/api/v1/medications", headers=me["headers"] | k, json={"name": "metformin"})
    assert retry.json() == r.json() and len(client.get("/api/v1/medications", headers=me["headers"]).json()) == 1
    old_id = r.json()["medication"]["medication_id"]
    fixed = client.put(
        f"/api/v1/medications/{old_id}",
        headers=me["headers"],
        json={"name": "metformin", "product_set_id": metformin_product(client, me)},
    )
    assert fixed.status_code == 200 and fixed.json()["medication"]["matching_status"] == "CONFIRMED"
    assert fixed.json()["twin_version"] == 2
    listed = client.get("/api/v1/medications", headers=me["headers"]).json()
    assert [m["medication_id"] for m in listed] == [fixed.json()["medication"]["medication_id"]]
    assert client.get(f"/api/v1/medications/{old_id}", headers=me["headers"]).status_code == 200  # history kept
    stale = client.put(f"/api/v1/medications/{old_id}", headers=me["headers"], json={"name": "metformin"})
    assert stale.status_code == 409


# ---- Two accounts (NFR07) ----------------------------------------------------------------------------------------


def test_another_users_records_cannot_be_read_or_changed(client: TestClient) -> None:
    alice, bob = register(client, "Alice"), register(client, "Bob")
    goal = client.post(
        "/api/v1/profile/goals", headers=alice["headers"] | key(), json={"goal_type": "general_health"}
    ).json()["goal"]
    lab = client.post(
        "/api/v1/profile/labs",
        headers=alice["headers"] | key(),
        json={"test_name": "LDL", "value": 3.1, "unit": "mmol/L", "test_date": "2026-10-01"},
    ).json()["lab"]
    med = client.post("/api/v1/medications", headers=alice["headers"] | key(), json={"name": "metformin"}).json()[
        "medication"
    ]

    gid, lid, mid = goal["goal_id"], lab["lab_result_id"], med["medication_id"]
    assert client.get(f"/api/v1/medications/{mid}", headers=bob["headers"]).status_code == 404
    assert client.put(f"/api/v1/medications/{mid}", headers=bob["headers"], json={"name": "x"}).status_code == 404
    assert (
        client.put(
            f"/api/v1/profile/goals/{gid}", headers=bob["headers"], json={"goal_type": "weight_gain"}
        ).status_code
        == 404
    )
    assert client.delete(f"/api/v1/profile/goals/{gid}", headers=bob["headers"]).status_code == 404
    lab_body = {"test_name": "LDL", "value": 1, "unit": "mmol/L", "test_date": "2026-10-01"}
    assert client.put(f"/api/v1/profile/labs/{lid}", headers=bob["headers"], json=lab_body).status_code == 404
    assert client.get("/api/v1/medications", headers=bob["headers"]).json() == []
    assert profile(client, bob)["goals"] == [] and profile(client, bob)["labs"] == []
    assert versions(client, bob) == []
    # Alice's records are untouched
    assert len(profile(client, alice)["goals"]) == 1 and len(versions(client, alice)) == 3


# ---- Twin (FR16, UC12) --------------------------------------------------------------------------------------------


def test_twin_current_and_version_detail(client: TestClient) -> None:
    me = register(client)
    assert client.get("/api/v1/twin", headers=me["headers"]).json()["current_version"] == 0
    client.put("/api/v1/profile", headers=me["headers"], json={"height_cm": 180})
    client.post("/api/v1/medications", headers=me["headers"] | key(), json={"name": "metformin"})
    twin = client.get("/api/v1/twin", headers=me["headers"]).json()
    assert twin["current_version"] == 2 and twin["snapshot"]["person"]["height_cm"] == "180"
    assert twin["snapshot"]["medications"][0]["status"] == "NEEDS_PRODUCT"
    v = versions(client, me)
    assert [x["version"] for x in v] == [2, 1] and v[0]["reason"] == "Medication added"
    assert v[0]["sources"][0]["record_type"] == "medication"
    assert client.get("/api/v1/twin/versions/9", headers=me["headers"]).status_code == 404
    detail = client.get("/api/v1/twin/versions/1", headers=me["headers"]).json()
    assert detail["snapshot"]["medications"] == [] and detail["snapshot"]["person"]["height_cm"] == "180"


def test_concurrent_saves_get_distinct_versions(client: TestClient) -> None:
    import concurrent.futures

    me = register(client)

    def save(i: int) -> int | None:
        r = client.put("/api/v1/profile", headers=me["headers"], json={"location": f"City {i}"})
        assert r.status_code == 200
        value: int | None = r.json()["twin_version"]
        return value

    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        made = [v for v in pool.map(save, range(6)) if v is not None]
    assert sorted(made) == list(range(1, len(made) + 1))  # no duplicate or skipped version numbers
    assert uuid.UUID(client.get("/api/v1/twin", headers=me["headers"]).json()["twin_id"])
