"""INC-03 acceptance tests: photo upload to private storage, quality checks, analysis with a fake model, candidates,
the allergy prompt (R9), Confirm as the only step that changes the twin, timeouts, abandon and cleanup.

The photo model is replaced by a fake; storage (MinIO), the database, the KG and the job code are real. The queue runs
the job in-process instead of in the worker, so the test controls the model's answer.
"""

import io
import os
import subprocess
import sys
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from tests.helpers import clear_rate_limits, key, load_reference_data, register, services_up

pytestmark = pytest.mark.integration

if not services_up():
    pytest.skip("PostgreSQL/Redis not reachable (start them with docker compose)", allow_module_level=True)

API_DIR = Path(__file__).resolve().parents[1]


def jpeg(kind: str = "meal", size: tuple[int, int] = (800, 600)) -> bytes:
    """A synthetic photo: "meal" has shapes and edges, "dark" is nearly black, "flat" has no detail at all."""
    colour = {"meal": (200, 180, 150), "dark": (8, 8, 10), "flat": (128, 128, 128)}[kind]
    im = Image.new("RGB", size, colour)
    if kind == "meal":
        d = ImageDraw.Draw(im)
        d.ellipse((100, 100, 700, 500), fill=(240, 240, 240), outline=(40, 40, 40), width=6)
        d.rectangle((250, 200, 400, 350), fill=(230, 200, 60))
        d.ellipse((420, 220, 580, 380), fill=(120, 70, 30))
        for x in range(0, size[0], 40):
            d.line((x, 0, x, 60), fill=(20, 90, 20), width=3)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=90)
    return buf.getvalue()


class FakeAnalyzer:
    name = "fake"
    model_id = "fake-vlm"

    def __init__(self, outcome: str = "ok", names: list[tuple[str, float | None]] | None = None) -> None:
        self.outcome = outcome
        self.names = names if names is not None else [("white rice", 150.0), ("tahini", 20.0), ("pita bread", None)]
        self.calls = 0

    def ready(self) -> tuple[bool, str]:
        return True, "fake"

    def analyze(self, jpeg: bytes, timeout_s: float) -> Any:
        from app.analyzer.base import AnalyzerResult, Prediction

        self.calls += 1
        assert jpeg[:2] == b"\xff\xd8"  # the stored JPEG reaches the model
        if self.outcome != "ok":
            return AnalyzerResult(self.outcome, self.name, self.model_id, latency_ms=30000,  # type: ignore[arg-type]
                                  message="The photo model did not answer within 30 seconds.")  # fmt: skip
        preds = [Prediction(n, g) for n, g in self.names]
        raw = '{"foods": [' + ", ".join(f'{{"name": "{n}", "grams": {g or "null"}}}' for n, g in self.names) + "]}"
        return AnalyzerResult("ok", self.name, self.model_id, "fake-1", preds, raw, 1234, dish="rice with tahini")


@pytest.fixture(scope="module")
def client() -> Iterator[TestClient]:
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=API_DIR, check=True, env=os.environ.copy())
    load_reference_data()
    from app.main import create_app

    clear_rate_limits()
    with TestClient(create_app()) as c:
        yield c
    clear_rate_limits()


class Queue:
    """Stands in for RQ: runs the analysis job at once, and records scheduled cleanups."""

    def __init__(self) -> None:
        self.scheduled: list[tuple[timedelta, str, tuple[Any, ...]]] = []
        self.run = True

    def enqueue(self, func_path: str, job_id: str, timeout_s: int, **kwargs: Any) -> None:
        from app.analyzer import job

        assert func_path == "app.analyzer.job.run_analysis" and timeout_s >= 30
        if self.run:
            job.run_analysis(**kwargs)

    def enqueue_in(self, delay: timedelta, func_path: str, *args: Any) -> None:
        self.scheduled.append((delay, func_path, args))

    def get_queue(self) -> "Queue":
        return self


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[FakeAnalyzer, Queue]]:
    from app.analyzer import job
    from app.jobs import queue as rq
    from app.meals import photo

    model, q = FakeAnalyzer(), Queue()
    monkeypatch.setattr(job, "ANALYZER_FACTORY", lambda: model)
    monkeypatch.setattr(photo, "get_analyzer", lambda: model)
    monkeypatch.setattr(rq, "enqueue", q.enqueue)
    monkeypatch.setattr(rq, "get_queue", q.get_queue)
    monkeypatch.setattr(rq, "fetch", lambda job_id: None)
    yield model, q


@pytest.fixture
def user(client: TestClient) -> dict[str, Any]:
    clear_rate_limits()
    return register(client)


def start(client: TestClient, user: dict[str, Any], photo: bytes | None = None) -> dict[str, Any]:
    r = client.post("/api/v1/photo-meals", headers=user["headers"] | key())
    assert r.status_code == 201, r.text
    draft: dict[str, Any] = r.json()
    assert draft["status"] == "awaiting_upload" and draft["upload_url"]
    if photo is not None:
        put = httpx.put(draft["upload_url"], content=photo, headers={"Content-Type": "image/jpeg"}, timeout=10)
        assert put.status_code == 200, put.text
    return draft


def analyze(client: TestClient, user: dict[str, Any], draft_id: str) -> dict[str, Any]:
    r = client.post(f"/api/v1/photo-meals/{draft_id}/analyze", headers=user["headers"] | key())
    assert r.status_code == 202, r.text
    body: dict[str, Any] = r.json()
    return body


def twin_version(client: TestClient, user: dict[str, Any]) -> int:
    v: int = client.get("/api/v1/twin", headers=user["headers"]).json()["current_version"]
    return v


def set_allergies(client: TestClient, user: dict[str, Any], items: list[str] | None) -> None:
    allergies = {"declared": "listed", "items": items} if items else {"declared": "none", "items": []}
    r = client.put("/api/v1/profile", json={"allergies": allergies}, headers=user["headers"])
    assert r.status_code == 200, r.text


def picked(c: dict[str, Any]) -> dict[str, Any]:
    """The pre-selected record, or the first option, as a user would pick it in the app."""
    return c["food"] or c["options"][0]


def confirm_body(draft: dict[str, Any], keep: list[int], **extra: Any) -> dict[str, Any]:
    cands = draft["analysis"]["candidates"]
    items = [
        {"food_id": picked(cands[i])["food_id"], "grams": cands[i]["estimate_grams"] or 60, "candidate_index": i}
        for i in keep
    ]
    decisions = [{"index": c["index"], "decision": "accepted" if c["index"] in keep else "rejected"} for c in cands]
    return {"meal_time": datetime.now(UTC).isoformat(), "meal_type": "lunch", "items": items,
            "decisions": decisions} | extra  # fmt: skip


# ---- Photo -> candidates; nothing changes the twin until Confirm (FR07, FR08) ----------------------------------------


def test_photo_to_candidates_and_only_confirm_changes_the_twin(
    client: TestClient, user: dict[str, Any], fake: tuple[FakeAnalyzer, Queue]
) -> None:
    model, q = fake
    set_allergies(client, user, None)  # explicitly no allergies
    v0 = twin_version(client, user)
    draft = start(client, user, jpeg())
    assert q.scheduled and q.scheduled[0][0] == timedelta(hours=24)  # abandoned photos are cleaned up
    assert q.scheduled[0][1] == "app.analyzer.job.cleanup_draft"
    out = analyze(client, user, draft["draft_id"])
    assert out["status"] == "ready", out
    a = out["analysis"]
    assert (a["analyzer"], a["model_id"], a["model_version"]) == ("fake", "fake-vlm", "fake-1")  # NFR11
    assert a["prompt_version"] and a["latency_ms"] == 1234 and a["uncertainty_note"]
    assert a["dish"] == "rice with tahini"  # the model's dish name is stored and shown as a prediction
    cands = a["candidates"]
    assert [c["predicted_name"] for c in cands] == ["white rice", "tahini", "pita bread"]
    assert all(c["status"] == "predicted" for c in cands)
    rice, tahini, pita = cands
    assert rice["estimate_grams"] == 150 and pita["estimate_grams"] is None
    assert rice["food"]["fdc_id"] == "169757" and rice["match"] == "alias"
    assert rice["kg"]["status"] == "RESOLVED"
    assert "wheat" in pita["contains"]  # declared by the catalogue: pita bread contains wheat
    # a plain name hit is offered, not pre-selected: "spaghetti" could otherwise become "Spaghetti, spinach, dry"
    assert pita["food"] is None and pita["match"] == "name" and pita["options"]
    assert a["allergy"]["status"] == "no_allergies"
    assert out["photo_url"] and out["upload_url"] is None

    # nothing is a meal yet
    assert twin_version(client, user) == v0
    assert client.get("/api/v1/meals", headers=user["headers"]).json() == []
    assert client.get(f"/api/v1/meals/{draft['draft_id']}", headers=user["headers"]).status_code == 404

    body = confirm_body(out, keep=[0, 2])  # tahini rejected
    k = key()
    r = client.post(f"/api/v1/photo-meals/{draft['draft_id']}/confirm", json=body, headers=user["headers"] | k)
    assert r.status_code == 200, r.text
    saved = r.json()
    assert saved["twin_version"] == v0 + 1
    meal = saved["meal"]
    assert meal["source"] == "photo" and meal["photo_url"]
    assert [i["fdc_id"] for i in meal["items"]] == ["169757", picked(pita)["fdc_id"]]  # the rejected one is excluded
    again = client.post(f"/api/v1/photo-meals/{draft['draft_id']}/confirm", json=body, headers=user["headers"] | k)
    assert again.json() == saved and twin_version(client, user) == v0 + 1  # a retried Confirm adds nothing
    other = client.post(f"/api/v1/photo-meals/{draft['draft_id']}/confirm", json=body, headers=user["headers"] | key())
    assert (other.status_code, other.json()["code"]) == (409, "not_a_draft")
    listed = client.get("/api/v1/meals", headers=user["headers"]).json()
    assert [m["meal_id"] for m in listed] == [draft["draft_id"]]
    assert client.get(f"/api/v1/photo-meals/{draft['draft_id']}", headers=user["headers"]).json()["status"] == (
        "confirmed"
    )


# ---- R9: a predicted allergen asks the user to confirm ---------------------------------------------------------


def test_predicted_tahini_with_sesame_allergy_asks_to_confirm(
    client: TestClient, user: dict[str, Any], fake: tuple[FakeAnalyzer, Queue]
) -> None:
    set_allergies(client, user, ["sesame", "wheat"])
    draft = start(client, user, jpeg())
    out = analyze(client, user, draft["draft_id"])
    a = out["analysis"]
    assert a["allergy"]["status"] == "please_confirm"
    assert "Sesame" in a["allergy"]["message"] and "Wheat" in a["allergy"]["message"]
    flags = {c["predicted_name"]: c["allergy_flags"] for c in a["candidates"]}
    assert [f["allergen_id"] for f in flags["tahini"]] == ["sesame"]
    assert {(f["allergen_id"], f["via"]) for f in flags["pita bread"]} == {("wheat", "wheat")}
    assert flags["white rice"] == []

    url = f"/api/v1/photo-meals/{draft['draft_id']}/confirm"
    refused = client.post(url, json=confirm_body(out, keep=[0, 1]), headers=user["headers"] | key())
    assert (refused.status_code, refused.json()["code"]) == (409, "allergy_confirmation_needed")
    assert "Sesame" in refused.json()["message"]
    assert client.get("/api/v1/meals", headers=user["headers"]).json() == []  # not a silent pass
    only_rice = client.post(url, json=confirm_body(out, keep=[0]), headers=user["headers"] | key())
    assert only_rice.status_code == 409  # no match is not a clearance: rice is named as not checked, not as a match
    assert "may contain" not in only_rice.json()["message"] and "white rice" in only_rice.json()["message"]


def test_confirm_rechecks_the_food_the_user_picked(
    client: TestClient, user: dict[str, Any], fake: tuple[FakeAnalyzer, Queue]
) -> None:
    model, _ = fake
    model.names = [("white rice", 150.0)]  # nothing to warn about in the prediction
    set_allergies(client, user, ["wheat"])
    draft = start(client, user, jpeg())
    out = analyze(client, user, draft["draft_id"])
    assert out["analysis"]["candidates"][0]["allergy_flags"] == []
    pita = client.get("/api/v1/foods/search", params={"q": "pita bread"}, headers=user["headers"]).json()["results"][0]
    body = confirm_body(out, keep=[0])
    body["items"][0]["food_id"] = pita["food_id"]  # the user picks a food the catalogue says contains wheat
    r = client.post(f"/api/v1/photo-meals/{draft['draft_id']}/confirm", json=body, headers=user["headers"] | key())
    assert (r.status_code, r.json()["code"]) == (409, "allergy_confirmation_needed"), r.text
    assert "Wheat" in r.json()["message"]
    body["allergy_confirmed"] = True
    ok = client.post(f"/api/v1/photo-meals/{draft['draft_id']}/confirm", json=body, headers=user["headers"] | key())
    assert ok.status_code == 200, ok.text


@pytest.mark.parametrize("allergy", ["wheat", "kiwi"])  # kiwi: an allergy the graph does not cover at all
def test_foods_the_graph_cannot_clear_are_never_saved_silently(
    client: TestClient, user: dict[str, Any], fake: tuple[FakeAnalyzer, Queue], allergy: str
) -> None:
    """Spaghetti and bulgur are wheat, but the graph maps only raw foods: the user must be asked, not passed."""
    model, _ = fake
    model.names = [("spaghetti", 200.0), ("bulgur wheat", 80.0)]
    set_allergies(client, user, [allergy])
    draft = start(client, user, jpeg())
    out = analyze(client, user, draft["draft_id"])
    note = out["analysis"]["allergy"]
    assert note["status"] == "not_cleared" and allergy in note["message"].lower()
    for c in out["analysis"]["candidates"]:  # the small test catalogue has neither food: pick any record
        c["food"] = client.get("/api/v1/foods/search", params={"q": "rice"}, headers=user["headers"]).json()["results"][
            0
        ]
    body, url, h = confirm_body(out, keep=[0, 1]), f"/api/v1/photo-meals/{draft['draft_id']}/confirm", key()
    r = client.post(url, json=body, headers=user["headers"] | h)
    assert (r.status_code, r.json()["code"]) == (409, "allergy_confirmation_needed"), r.text
    assert "spaghetti" in r.json()["message"] and "bulgur wheat" in r.json()["message"]
    ok = client.post(url, json=body | {"allergy_confirmed": True}, headers=user["headers"] | h)  # same key, as the app
    assert ok.status_code == 200, ok.text


def test_allergy_confirmed_saves_and_records_the_decision(
    client: TestClient, user: dict[str, Any], fake: tuple[FakeAnalyzer, Queue]
) -> None:
    set_allergies(client, user, ["sesame"])
    draft = start(client, user, jpeg())
    out = analyze(client, user, draft["draft_id"])
    body = confirm_body(out, keep=[0, 1], allergy_confirmed=True)
    r = client.post(f"/api/v1/photo-meals/{draft['draft_id']}/confirm", json=body, headers=user["headers"] | key())
    assert r.status_code == 200, r.text
    import asyncio

    from sqlalchemy import select
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    from app.core.config import get_settings
    from app.db.models import FoodItem, MealAnalysis

    async def read() -> tuple[dict[str, Any] | None, list[Any]]:
        engine = create_async_engine(get_settings().database_url)
        async with async_sessionmaker(engine)() as db:
            a = await db.scalar(select(MealAnalysis).where(MealAnalysis.meal_id == uuid.UUID(draft["draft_id"])))
            fi = (await db.scalars(select(FoodItem).where(FoodItem.meal_id == uuid.UUID(draft["draft_id"])))).all()
            decisions = a.decisions if a else None
        await engine.dispose()
        return decisions, [(float(x.estimated_grams or 0), float(x.confirmed_grams or 0)) for x in fi]

    decisions, grams = asyncio.run(read())
    assert decisions is not None and decisions["allergy_confirmed"] is True
    assert [d["decision"] for d in decisions["decisions"]] == ["accepted", "accepted", "rejected"]
    assert grams[0] == (150.0, 150.0)  # the model's estimate is kept apart from what the user confirmed


def test_allergies_unknown_are_not_treated_as_none(
    client: TestClient, user: dict[str, Any], fake: tuple[FakeAnalyzer, Queue]
) -> None:
    draft = start(client, user, jpeg())
    out = analyze(client, user, draft["draft_id"])
    assert out["analysis"]["allergy"]["status"] == "allergies_unknown"


# ---- Unusable photos and failures end UNRESOLVED with manual entry (SI01, NFR02) -------------------------------


@pytest.mark.parametrize(
    ("photo", "code"),
    [
        (b"not a photo at all", "not_an_image"),
        (jpeg(size=(200, 150)), "too_small"),
        (jpeg("dark"), "too_dark"),
        (jpeg("flat"), "too_blurry"),
    ],
)
def test_unusable_photo_gets_a_clear_reason(
    client: TestClient, user: dict[str, Any], fake: tuple[FakeAnalyzer, Queue], photo: bytes, code: str
) -> None:
    model, _ = fake
    draft = start(client, user, photo)
    out = analyze(client, user, draft["draft_id"])
    assert out["status"] == "unresolved"
    assert (out["analysis"]["status"], out["analysis"]["reason"]) == ("unresolved", code)
    assert out["analysis"]["message"] and out["manual_entry_note"]
    assert out["upload_url"]  # the user can take the photo again
    assert model.calls == 0  # no model call for an unusable photo


def test_model_timeout_ends_unresolved_and_manual_entry_still_works(
    client: TestClient, user: dict[str, Any], fake: tuple[FakeAnalyzer, Queue]
) -> None:
    model, _ = fake
    model.outcome = "timeout"
    v0 = twin_version(client, user)
    draft = start(client, user, jpeg())
    out = analyze(client, user, draft["draft_id"])
    assert (out["status"], out["analysis"]["reason"]) == ("unresolved", "timeout")
    assert out["analysis"]["candidates"] == [] and twin_version(client, user) == v0
    rice = client.get("/api/v1/foods/search", params={"q": "169757"}, headers=user["headers"]).json()["results"][0]
    body = {"meal_time": datetime.now(UTC).isoformat(), "items": [{"food_id": rice["food_id"], "grams": 150}]}
    r = client.post(f"/api/v1/photo-meals/{draft['draft_id']}/confirm", json=body, headers=user["headers"] | key())
    assert r.status_code == 200 and r.json()["twin_version"] == v0 + 1  # manual entry keeps the photo


def test_lost_job_becomes_a_timeout(
    client: TestClient, user: dict[str, Any], fake: tuple[FakeAnalyzer, Queue], monkeypatch: pytest.MonkeyPatch
) -> None:
    _, q = fake
    q.run = False  # the worker never runs it
    draft = start(client, user, jpeg())
    assert analyze(client, user, draft["draft_id"])["status"] == "analysing"
    from app.meals import photo

    monkeypatch.setattr(photo, "JOB_GRACE", timedelta(seconds=-120))  # pretend the budget has passed
    monkeypatch.setattr(photo.get_settings(), "analysis_timeout_s", 5)
    out = client.get(f"/api/v1/photo-meals/{draft['draft_id']}", headers=user["headers"]).json()
    assert (out["status"], out["analysis"]["reason"]) == ("unresolved", "timeout")


def test_analysis_switched_off_offers_manual_entry(
    client: TestClient, user: dict[str, Any], fake: tuple[FakeAnalyzer, Queue], monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.meals import photo

    monkeypatch.setattr(photo, "get_analyzer", lambda: None)
    draft = start(client, user, jpeg())
    out = analyze(client, user, draft["draft_id"])
    assert (out["status"], out["analysis"]["reason"]) == ("unresolved", "not_configured")


def test_analyze_before_upload_is_refused(client: TestClient, user: dict[str, Any], fake: Any) -> None:
    draft = start(client, user, None)
    r = client.post(f"/api/v1/photo-meals/{draft['draft_id']}/analyze", headers=user["headers"] | key())
    assert (r.status_code, r.json()["code"]) == (409, "photo_missing")


# ---- Privacy: signed links, ownership, deletion (NFR07, rule 9) ------------------------------------------------


def test_photos_are_private_and_owned(client: TestClient, user: dict[str, Any], fake: Any) -> None:
    draft = start(client, user, jpeg())
    out = analyze(client, user, draft["draft_id"])
    key_part = out["photo_url"].split("?")[0]
    assert httpx.get(key_part, timeout=5).status_code == 403  # no anonymous access without the signature
    assert httpx.get(out["photo_url"], timeout=5).status_code == 200
    assert "X-Amz-Expires=" in out["photo_url"]
    other = register(client, "Other")
    for method, path in (("get", ""), ("post", "/analyze"), ("delete", "")):
        r = getattr(client, method)(f"/api/v1/photo-meals/{draft['draft_id']}{path}", headers=other["headers"] | key())
        assert r.status_code == 404, (method, path)


def test_abandon_deletes_the_photo(client: TestClient, user: dict[str, Any], fake: Any) -> None:
    draft = start(client, user, jpeg())
    photo_url = client.get(f"/api/v1/photo-meals/{draft['draft_id']}", headers=user["headers"]).json()["photo_url"]
    r = client.delete(f"/api/v1/photo-meals/{draft['draft_id']}", headers=user["headers"])
    assert r.status_code == 200 and r.json()["status"] == "abandoned" and r.json()["photo_url"] is None
    assert httpx.get(photo_url, timeout=5).status_code == 404


def test_cleanup_removes_old_draft_photos_only(client: TestClient, user: dict[str, Any], fake: Any) -> None:
    import asyncio

    from sqlalchemy import update
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    from app.analyzer.job import cleanup_draft
    from app.core.config import get_settings
    from app.db.models import Meal

    old, fresh = start(client, user, jpeg()), start(client, user, jpeg())

    async def age() -> None:
        engine = create_async_engine(get_settings().database_url)
        async with async_sessionmaker(engine)() as db, db.begin():
            await db.execute(
                update(Meal)
                .where(Meal.meal_id == uuid.UUID(old["draft_id"]))
                .values(created_at=datetime.now(UTC) - timedelta(hours=25))
            )
        await engine.dispose()

    asyncio.run(age())
    assert cleanup_draft(old["draft_id"]) == 1
    assert cleanup_draft(fresh["draft_id"]) == 0
    states = [client.get(f"/api/v1/photo-meals/{d['draft_id']}", headers=user["headers"]).json() for d in (old, fresh)]
    assert [s["status"] for s in states] == ["abandoned", "awaiting_upload"]


def test_analyzer_info(client: TestClient, user: dict[str, Any], fake: Any) -> None:
    r = client.get("/api/v1/photo-meals/analyzer", headers=user["headers"])
    assert r.json() == {"analyzer": "fake", "model_id": "fake-vlm", "ready": True, "message": "fake"}
