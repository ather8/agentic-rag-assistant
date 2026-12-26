import asyncio

import pytest
from pydantic import SecretStr

from app.config import settings
from app.main import app
from app.upload_limit import MULTIPART_ALLOWANCE

LIMIT = 1000 + MULTIPART_ALLOWANCE
CHUNK = 16 * 1024


@pytest.fixture(autouse=True)
def small_limit(monkeypatch):
    monkeypatch.setattr(settings, "api_key", SecretStr("test-key"))
    monkeypatch.setattr(settings, "max_upload_bytes", 1000)


def post(extra_headers, chunks):
    """Send a multipart upload straight to the ASGI app. Returns (status, chunks read)."""
    head = b'--b\r\nContent-Disposition: form-data; name="file"; filename="a.txt"\r\n\r\n'
    reads, sent = [], []

    async def receive():
        reads.append(1)
        body = head if len(reads) == 1 else b"x" * CHUNK
        return {"type": "http.request", "body": body, "more_body": len(reads) < chunks}

    async def send(message):
        sent.append(message)

    scope = {
        "type": "http",
        "method": "POST",
        "path": "/documents",
        "root_path": "",
        "query_string": b"",
        "headers": [
            (b"content-type", b"multipart/form-data; boundary=b"),
            (b"x-api-key", b"test-key"),
            *extra_headers,
        ],
    }
    asyncio.run(app(scope, receive, send))
    return sent[0]["status"], len(reads)


def test_declared_oversize_is_refused_without_reading():
    assert post([(b"content-length", str(LIMIT + 1).encode())], chunks=100) == (413, 0)


def test_chunked_upload_stops_once_past_the_limit():
    status, reads = post([], chunks=100)
    assert status == 413
    assert reads <= LIMIT // CHUNK + 2
