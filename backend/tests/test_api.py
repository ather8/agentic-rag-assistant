import pytest
from sqlalchemy import func, select

from app.models import Chunk, Document
from tests.test_parsing import make_pdf


@pytest.fixture
def client(session, embedder, monkeypatch):
    """API client on the clean test database, with the fake embedder swapped in."""
    from fastapi.testclient import TestClient
    from pydantic import SecretStr

    from app.config import settings
    from app.main import app, get_embedder_dep

    app.dependency_overrides[get_embedder_dep] = lambda: embedder
    monkeypatch.setattr(settings, "api_key", SecretStr("test-key"))
    yield TestClient(app, headers={"X-API-Key": "test-key"})  # no `with`: skips startup, the session fixture already did init_db
    app.dependency_overrides.clear()


def upload(client, name, data, content_type="text/plain"):
    return client.post("/documents", files={"file": (name, data, content_type)})


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_upload_txt_returns_document(client):
    response = upload(client, "notes.txt", b"Paris is the capital of France.")
    assert response.status_code == 201
    body = response.json()
    assert body["filename"] == "notes.txt"
    assert body["n_chunks"] == 1
    assert body["id"] >= 1


def test_upload_pdf(client):
    response = upload(client, "a.pdf", make_pdf(["Cats purr", "Dogs bark"]), "application/pdf")
    assert response.status_code == 201
    assert response.json()["n_chunks"] == 2


def test_unsupported_type_is_415(client):
    response = upload(client, "report.docx", b"data")
    assert response.status_code == 415
    assert ".docx" in response.json()["detail"]


def test_bad_encoding_is_422(client):
    response = upload(client, "a.txt", "café".encode("latin-1"))
    assert response.status_code == 422
    assert "UTF-8" in response.json()["detail"]


def test_empty_file_is_422(client):
    assert upload(client, "a.txt", b"").status_code == 422


def test_too_large_is_413(client, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "max_upload_bytes", 10)
    assert upload(client, "a.txt", b"x" * 11).status_code == 413
    assert upload(client, "a.txt", b"x" * 10).status_code == 201


def test_missing_file_field_is_422(client):
    assert client.post("/documents").status_code == 422


def test_list_documents_newest_first(client):
    upload(client, "first.txt", b"one")
    upload(client, "second.txt", b"two")
    names = [d["filename"] for d in client.get("/documents").json()]
    assert names == ["second.txt", "first.txt"]


def test_delete_removes_document_and_chunks(client, session):
    doc_id = upload(client, "a.txt", b"hello there").json()["id"]
    assert client.delete(f"/documents/{doc_id}").status_code == 204
    assert client.get("/documents").json() == []
    session.expire_all()
    assert session.scalar(select(func.count()).select_from(Document)) == 0
    assert session.scalar(select(func.count()).select_from(Chunk)) == 0


def test_delete_missing_is_404(client):
    assert client.delete("/documents/999").status_code == 404
