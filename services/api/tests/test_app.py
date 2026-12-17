"""Unit tests that need no running services: error format, request IDs, idempotency header, health when down,
and the data model covering every ERD-1 table."""

import json
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.db.base import Base
from app.db.models import ERD1_TABLES, EXTENSION_TABLES
from app.db.models.enums import CHECK_RESULTS, RECOMMENDATION_STATUSES
from app.main import create_app

UNREACHABLE = {
    "DATABASE_URL": "postgresql+asyncpg://nobody:nothing@127.0.0.1:1/none",
    "REDIS_URL": "redis://127.0.0.1:1/0",
    "S3_ENDPOINT": "http://127.0.0.1:1",
}


@pytest.fixture(scope="module", autouse=True)
def services_unreachable() -> Iterator[None]:
    """These tests prove behaviour with every service down, even when the real stack is running."""
    with pytest.MonkeyPatch.context() as mp:
        for key, value in UNREACHABLE.items():
            mp.setenv(key, value)
        get_settings.cache_clear()
        yield
    get_settings.cache_clear()


@pytest.fixture(scope="module")
def client(services_unreachable: None) -> Iterator[TestClient]:
    with TestClient(create_app()) as c:
        yield c


def test_every_erd1_table_and_extension_is_modelled() -> None:
    assert ERD1_TABLES | EXTENSION_TABLES == set(Base.metadata.tables)
    assert len(ERD1_TABLES) == 30


def test_status_vocabularies_match_claude_md() -> None:
    assert CHECK_RESULTS == ("PASSED", "FAILED", "UNRESOLVED", "NOT_APPLICABLE", "ERROR")
    assert len(RECOMMENDATION_STATUSES) == 7 and "RELEASED" in RECOMMENDATION_STATUSES
    assert not any("SAFE" in s for s in RECOMMENDATION_STATUSES + CHECK_RESULTS)


def test_missing_values_are_nullable_not_zero() -> None:
    nutrient = Base.metadata.tables["food_nutrient"]
    assert nutrient.c.amount.server_default is None and nutrient.c.amount.default is None
    user = Base.metadata.tables["user"]
    for col in ("date_of_birth", "gender", "height_cm"):
        assert user.c[col].nullable and user.c[col].default is None


def test_photos_are_never_stored_in_postgres() -> None:
    from sqlalchemy import LargeBinary

    for table in Base.metadata.tables.values():
        assert not any(isinstance(c.type, LargeBinary) for c in table.columns), table.name


def test_unknown_route_uses_error_format(client: TestClient) -> None:
    r = client.get("/api/v1/nope")
    assert r.status_code == 404
    body = r.json()
    assert body["code"] == "not_found" and "message" in body and body["request_id"] == r.headers["x-request-id"]


def test_request_id_is_echoed_when_valid(client: TestClient) -> None:
    r = client.get("/api/v1/nope", headers={"X-Request-ID": "abc12345-test"})
    assert r.headers["x-request-id"] == "abc12345-test"
    r = client.get("/api/v1/nope", headers={"X-Request-ID": "bad id with spaces"})
    assert r.headers["x-request-id"] != "bad id with spaces"


def test_create_requires_idempotency_key() -> None:
    from app.common.errors import ApiError
    from app.common.idempotency import require_idempotency_key

    with pytest.raises(ApiError) as missing:
        require_idempotency_key(None)
    assert missing.value.status_code == 400 and missing.value.code == "idempotency_key_required"
    with pytest.raises(ApiError) as bad:
        require_idempotency_key("bad key!")
    assert bad.value.code == "idempotency_key_invalid"
    assert require_idempotency_key("a1b2c3d4-retry") == "a1b2c3d4-retry"


def test_protected_routes_reject_missing_token(client: TestClient) -> None:
    for method, path in (("get", "/api/v1/profile"), ("post", "/api/v1/jobs/ping"), ("get", "/api/v1/twin")):
        r = client.request(method, path)
        assert r.status_code == 401 and r.json()["code"] == "unauthorized"


def test_validation_error_names_field_without_echoing_value(client: TestClient) -> None:
    r = client.post("/api/v1/auth/register", json={"name": "A", "email": "a@example.com", "password": "Secret7"})
    assert r.status_code == 422
    assert r.json()["code"] == "validation_error" and r.json()["field"] == "password"
    assert "Secret7" not in r.text


def test_health_reports_down_services_instead_of_crashing(client: TestClient) -> None:
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "degraded"
    assert body["services"]["database"]["status"] == "down"
    assert body["services"]["redis"]["status"] == "down"
    assert body["services"]["storage"]["status"] == "down"
    assert set(body["services"]) == {"database", "redis", "storage", "kg"}


def test_logs_carry_no_paths_or_bodies(capsys: pytest.CaptureFixture[str]) -> None:
    import uuid

    from app.auth.security import create_access_token

    token, _ = create_access_token(uuid.uuid4(), "user", uuid.uuid4())
    with TestClient(create_app(), raise_server_exceptions=False) as client:
        capsys.readouterr()
        r = client.get(
            "/api/v1/jobs/00000000-0000-0000-0000-000000000000?email=someone@example.com",
            headers={"Authorization": f"Bearer {token}"},
        )
    assert r.status_code == 500 and r.json()["message"] == "Something went wrong."  # database is down here
    out = capsys.readouterr().out
    lines = [json.loads(x) for x in out.splitlines() if x.startswith("{")]
    request_logs = [x for x in lines if x.get("logger") == "humantwin.request"]
    assert request_logs and request_logs[-1]["route"] == "/api/v1/jobs/{job_id}"
    assert "example.com" not in out and token not in out
