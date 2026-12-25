import asyncio

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.config import settings
from app.main import app

# An invalid id gives 422 once the key is accepted, so no database is needed
URL = "/documents/not-a-number"


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setattr(settings, "api_key", SecretStr("test-key"))
    return TestClient(app)


@pytest.mark.parametrize("headers", [{}, {"X-API-Key": "wrong"}, {"X-API-Key": b"\xff"}])
def test_missing_or_wrong_key_is_401(api, headers):
    assert api.delete(URL, headers=headers).status_code == 401


def test_right_key_is_accepted(api):
    assert api.delete(URL, headers={"X-API-Key": "test-key"}).status_code == 422


def test_unset_key_closes_the_api(api, monkeypatch):
    monkeypatch.setattr(settings, "api_key", None)
    assert api.delete(URL, headers={"X-API-Key": ""}).status_code == 503


def test_health_stays_public(api):
    assert api.get("/health").status_code == 200


def test_rejected_upload_is_never_read(monkeypatch):
    monkeypatch.setattr(settings, "api_key", SecretStr("test-key"))
    reads, sent = [], []

    async def receive():
        reads.append(1)
        return {"type": "http.request", "body": b"x" * 1024, "more_body": False}

    async def send(message):
        sent.append(message)

    scope = {
        "type": "http",
        "method": "POST",
        "path": "/documents",
        "root_path": "",
        "query_string": b"",
        "headers": [(b"content-type", b"multipart/form-data; boundary=b")],
    }
    asyncio.run(app(scope, receive, send))
    assert sent[0]["status"] == 401
    assert reads == []


@pytest.mark.parametrize("path", ["/docs", "/openapi.json"])
def test_docs_need_the_key(api, path):
    assert api.get(path).status_code == 401
