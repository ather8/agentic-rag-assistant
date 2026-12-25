import pytest
from langchain_core.messages import AIMessage

from app.generation import NO_ANSWER
from tests.test_agent import ScriptedModel, ask_for
from tests.test_api import client, upload  # noqa: F401  (client is a fixture)


def use_model(model):
    from app.main import app, get_agent_model_dep

    app.dependency_overrides[get_agent_model_dep] = lambda: model


def post(client, question="What is the capital of France?"):  # noqa: F811
    return client.post("/agent/ask", json={"question": question})


def scripted(*replies):
    use_model(ScriptedModel(messages=iter(replies)))


def test_answers_from_an_uploaded_document(client):  # noqa: F811
    upload(client, "fr.txt", b"Paris is the capital of France.")
    scripted(ask_for("capital of France"), AIMessage("Paris [1]."))
    body = post(client).json()
    assert (body["answer"], body["grounded"], body["citations_ok"]) == ("Paris [1].", True, True)
    source = body["sources"][0]
    assert (source["kind"], source["title"], source["cited"]) == ("document", "fr.txt", True)


@pytest.mark.parametrize("answer", ["Paris.", "Paris [7].", "Paris [1][7]."])
def test_flags_missing_or_invented_citations(client, answer):  # noqa: F811
    upload(client, "fr.txt", b"Paris is the capital of France.")
    scripted(ask_for("capital"), AIMessage(answer))
    assert post(client).json()["citations_ok"] is False


def test_refusal(client):  # noqa: F811
    scripted(AIMessage("From memory."))
    body = post(client).json()
    assert body == {"answer": NO_ANSWER, "grounded": False, "citations_ok": None, "sources": [], "saved": True}


def test_not_configured_is_503(client):  # noqa: F811
    use_model(None)
    assert post(client).status_code == 503


@pytest.mark.parametrize("provider_status, expected", [(429, 503), (500, 502)])
def test_model_failure(client, provider_status, expected):  # noqa: F811
    class ProviderError(Exception):
        status_code = provider_status

    class Failing(ScriptedModel):
        def _generate(self, *args, **kwargs):
            raise ProviderError("secret request details")

    use_model(Failing(messages=iter([])))
    response = post(client)
    assert response.status_code == expected
    assert "secret" not in response.text

def test_agent_answer_is_saved_and_can_be_reopened(client):  # noqa: F811
    upload(client, "fr.txt", b"Paris is the capital of France.")
    scripted(ask_for("capital of France"), AIMessage("Paris [1]."))

    response = post(client)
    assert response.status_code == 200

    listing = client.get("/history")
    assert listing.status_code == 200
    items = listing.json()
    assert len(items) == 1
    assert items[0]["question"] == "What is the capital of France?"
    assert items[0]["grounded"] is True

    detail = client.get(f"/history/{items[0]['id']}")
    assert detail.status_code == 200
    saved = detail.json()
    assert saved["answer"] == "Paris [1]."
    assert saved["citations_ok"] is True
    assert saved["sources"][0]["title"] == "fr.txt"


def test_history_can_be_deleted(client):  # noqa: F811
    scripted(AIMessage("I cannot answer that from the available sources."))
    post(client)
    item_id = client.get("/history").json()[0]["id"]

    assert client.delete(f"/history/{item_id}").status_code == 204
    assert client.get("/history").json() == []
    assert client.get(f"/history/{item_id}").status_code == 404


def test_history_list_validates_pagination(client):  # noqa: F811
    assert client.get("/history?limit=0").status_code == 422
    assert client.get("/history?offset=-1").status_code == 422


def test_history_search_matches_question_and_answer(client):  # noqa: F811
    from app.db import SessionLocal
    from app.models import QueryHistory

    with SessionLocal() as session:
        session.add_all([
            QueryHistory(question="Where is the Eiffel Tower?", answer="It is in Paris.", grounded=True, citations_ok=True, sources=[]),
            QueryHistory(question="Explain vector search", answer="Embeddings represent semantic meaning.", grounded=True, citations_ok=True, sources=[]),
            QueryHistory(question="What is RAG?", answer="Retrieval augmented generation combines retrieval and generation.", grounded=True, citations_ok=True, sources=[]),
        ])
        session.commit()

    question_match = client.get("/history?q=Eiffel")
    assert question_match.status_code == 200
    assert [item["question"] for item in question_match.json()] == ["Where is the Eiffel Tower?"]

    answer_match = client.get("/history?q=semantic+meaning")
    assert answer_match.status_code == 200
    assert [item["question"] for item in answer_match.json()] == ["Explain vector search"]

    assert client.get("/history?q=%20%20").status_code == 200
    assert client.get("/history?q=" + "x" * 201).status_code == 422


def test_history_search_paginates_filtered_results(client):  # noqa: F811
    from app.db import SessionLocal
    from app.models import QueryHistory

    with SessionLocal() as session:
        session.add_all([
            QueryHistory(question=f"Project note {index}", answer="Shared searchable phrase", grounded=True, citations_ok=True, sources=[])
            for index in range(3)
        ])
        session.commit()

    first = client.get("/history?q=searchable&limit=2&offset=0")
    second = client.get("/history?q=searchable&limit=2&offset=2")
    assert len(first.json()) == 2
    assert len(second.json()) == 1


def test_history_search_treats_wildcards_as_plain_text(client):  # noqa: F811
    from app.db import SessionLocal
    from app.models import QueryHistory

    with SessionLocal() as session:
        session.add_all([
            QueryHistory(question=question, answer="Answer", grounded=True, citations_ok=True, sources=[])
            for question in ["Is it 100% local?", "What is top_k?", "What does top-k mean?"]
        ])
        session.commit()

    for term, expected in [("%25", "Is it 100% local?"), ("top_k", "What is top_k?")]:
        found = client.get(f"/history?q={term}")
        assert [item["question"] for item in found.json()] == [expected]
        exported = client.get(f"/history/export?q={term}").text
        assert expected in exported
        assert "top-k" not in exported


def test_history_export_includes_all_matching_entries_and_sources(client):  # noqa: F811
    from app.db import SessionLocal
    from app.models import QueryHistory

    with SessionLocal() as session:
        session.add_all([
            QueryHistory(question="Export alpha", answer="Answer one", grounded=True, citations_ok=True,
                         sources=[{"n": 1, "title": "source.txt"}]),
            QueryHistory(question="Export beta", answer="Answer two", grounded=False, citations_ok=None, sources=[]),
        ])
        session.commit()

    response = client.get("/history/export?q=Export")
    assert response.status_code == 200
    assert "text/csv" in response.headers["content-type"]
    assert "attachment; filename=\"agentic-rag-query-history.csv\"" in response.headers["content-disposition"]
    assert "Export alpha" in response.text and "Export beta" in response.text
    assert "source.txt" in response.text
    assert response.headers["cache-control"] == "no-store"


def test_history_export_validates_search_length(client):  # noqa: F811
    assert client.get("/history/export?q=" + "x" * 201).status_code == 422


def test_answer_is_returned_when_history_cannot_be_saved(client, monkeypatch):  # noqa: F811
    from sqlalchemy.exc import OperationalError
    from sqlalchemy.orm import Session

    def fail(self):
        raise OperationalError("INSERT", {}, Exception("connection lost"))

    upload(client, "fr.txt", b"Paris is the capital of France.")
    scripted(ask_for("capital of France"), AIMessage("Paris [1]."))
    with monkeypatch.context() as patch:
        patch.setattr(Session, "commit", fail)
        response = post(client)

    assert response.status_code == 200
    assert (response.json()["answer"], response.json()["saved"]) == ("Paris [1].", False)
    assert client.get("/history").json() == []
