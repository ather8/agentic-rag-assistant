import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.auth import LOCKOUT_SECONDS, MAX_FAILURES, WINDOW_SECONDS, FailureLimiter, RequireApiKey
from app.config import settings

RIGHT = {"X-API-Key": "test-key"}
WRONG = {"X-API-Key": "wrong"}


async def ok_app(scope, receive, send):
    await send({"type": "http.response.start", "status": 200, "headers": []})
    await send({"type": "http.response.body", "body": b"ok"})


@pytest.fixture
def clock():
    return [1000.0]


@pytest.fixture
def guard(monkeypatch, clock):
    # A fresh middleware per test, so lockouts never leak into other tests
    monkeypatch.setattr(settings, "api_key", SecretStr("test-key"))
    middleware = RequireApiKey(ok_app)
    middleware.limiter = FailureLimiter(clock=lambda: clock[0])
    return middleware


def test_locks_after_ten_wrong_keys_then_recovers(guard, clock):
    client = TestClient(guard)
    for _ in range(MAX_FAILURES):
        assert client.get("/x", headers=WRONG).status_code == 401

    refused = client.get("/x", headers=RIGHT)
    assert refused.status_code == 429
    assert refused.headers["retry-after"] == str(LOCKOUT_SECONDS)
    assert client.get("/health").status_code == 200

    clock[0] += LOCKOUT_SECONDS
    assert client.get("/x", headers=RIGHT).status_code == 200


def test_each_address_is_counted_separately(guard):
    attacker = TestClient(guard, client=("10.0.0.1", 1))
    for _ in range(MAX_FAILURES):
        attacker.get("/x", headers=WRONG)
    assert attacker.get("/x", headers=RIGHT).status_code == 429
    assert TestClient(guard, client=("10.0.0.2", 1)).get("/x", headers=RIGHT).status_code == 200


def test_old_failures_and_missing_keys_do_not_count(guard, clock):
    client = TestClient(guard)
    for _ in range(MAX_FAILURES - 1):
        client.get("/x", headers=WRONG)
    clock[0] += WINDOW_SECONDS
    client.get("/x", headers=WRONG)
    for _ in range(MAX_FAILURES):
        client.get("/x")
    assert client.get("/x", headers=RIGHT).status_code == 200
