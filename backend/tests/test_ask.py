import pytest

from app.generation import NO_ANSWER, Answer, GenerationError
from tests.test_parsing import make_pdf


@pytest.fixture
def api(session, embedder, monkeypatch):
    """API client with the fake embedder and the extractive generator (no LLM needed)."""
    from fastapi.testclient import TestClient
    from pydantic import SecretStr

    from app.config import settings
    from app.generation import ExtractiveGenerator
    from app.main import app, get_embedder_dep, get_generator_dep

    app.dependency_overrides[get_embedder_dep] = lambda: embedder
    app.dependency_overrides[get_generator_dep] = lambda: ExtractiveGenerator()
    monkeypatch.setattr(settings, "api_key", SecretStr("test-key"))
    yield TestClient(app, headers={"X-API-Key": "test-key"})
    app.dependency_overrides.clear()


class StubGenerator:
    def __init__(self, answer=None, error=None):
        self.answer, self.error = answer, error

    def generate(self, question, passages):
        if self.error:
            raise self.error
        return self.answer


def use_generator(generator):
    from app.main import app, get_generator_dep

    app.dependency_overrides[get_generator_dep] = lambda: generator


def upload(api, name, data):
    response = api.post("/documents", files={"file": (name, data, "text/plain")})
    assert response.status_code == 201
    return response.json()


def seed(api):
    upload(api, "france.txt", b"Paris is the capital of France.")
    upload(api, "python.txt", b"Python is a programming language.")


def test_ask_returns_answer_with_ranked_sources(api):
    seed(api)
    response = api.post("/ask", json={"question": "What is the capital of France?"})
    assert response.status_code == 200
    body = response.json()
    assert body["grounded"] is True
    first = body["sources"][0]
    assert first["n"] == 1
    assert first["filename"] == "france.txt"
    assert first["page"] is None
    assert 0 < first["score"] <= 1.0
    assert first["snippet"] == "Paris is the capital of France."
    assert "[1] Paris is the capital of France." in body["answer"]


def test_ask_without_documents_refuses(api):
    body = api.post("/ask", json={"question": "Anything?"}).json()
    assert body == {"answer": NO_ANSWER, "grounded": False, "sources": []}


def test_top_k_limits_sources(api):
    for i in range(4):
        upload(api, f"{i}.txt", f"document number {i}".encode())
    body = api.post("/ask", json={"question": "document", "top_k": 2}).json()
    assert len(body["sources"]) == 2


def test_cited_flag_follows_the_answer(api):
    seed(api)
    use_generator(StubGenerator(Answer("Only the second one [2].", grounded=True, cited=[2])))
    sources = api.post("/ask", json={"question": "capital of France"}).json()["sources"]
    assert [s["cited"] for s in sources] == [False, True]


def test_refusal_still_returns_sources_but_none_cited(api):
    seed(api)
    use_generator(StubGenerator(Answer(NO_ANSWER, grounded=False, cited=[])))
    body = api.post("/ask", json={"question": "capital of France"}).json()
    assert body["grounded"] is False
    assert len(body["sources"]) == 2
    assert not any(s["cited"] for s in body["sources"])


def test_generation_failure_is_502(api):
    seed(api)
    use_generator(StubGenerator(error=GenerationError("Language model returned HTTP 429.")))
    response = api.post("/ask", json={"question": "capital of France"})
    assert response.status_code == 502
    assert "429" in response.json()["detail"]


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"question": ""},
        {"question": "   "},
        {"question": "x" * 2001},
        {"question": "ok", "top_k": 0},
        {"question": "ok", "top_k": 21},
    ],
)
def test_invalid_requests_are_422(api, payload):
    assert api.post("/ask", json=payload).status_code == 422


def test_pdf_page_is_in_sources(api):
    data = make_pdf(["Cats purr softly", "Rockets burn fuel"])
    api.post("/documents", files={"file": ("a.pdf", data, "application/pdf")})
    best = api.post("/ask", json={"question": "rockets fuel", "top_k": 1}).json()["sources"][0]
    assert best["page"] == 2


def test_arabic_question_finds_arabic_source(api):
    upload(api, "ar.txt", "القاهرة هي عاصمة مصر.".encode())
    upload(api, "en.txt", b"Python is a programming language.")
    best = api.post("/ask", json={"question": "ما هي عاصمة مصر؟", "top_k": 1}).json()
    assert best["sources"][0]["filename"] == "ar.txt"


def test_snippet_is_shorter_than_full_chunk(api):
    upload(api, "long.txt", ("word " * 100).encode())
    source = api.post("/ask", json={"question": "word"}).json()["sources"][0]
    assert len(source["snippet"]) == 200


def test_get_source_returns_full_chunk(api):
    upload(api, "long.txt", ("word " * 100).strip().encode())
    chunk_id = api.post("/ask", json={"question": "word"}).json()["sources"][0]["chunk_id"]
    response = api.get(f"/sources/{chunk_id}")
    assert response.status_code == 200
    body = response.json()
    assert body["filename"] == "long.txt"
    assert body["chunk_index"] == 0
    assert len(body["content"]) > 200


def test_get_missing_source_is_404(api):
    assert api.get("/sources/999").status_code == 404
