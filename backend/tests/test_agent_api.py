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
    assert body == {"answer": NO_ANSWER, "grounded": False, "citations_ok": None, "sources": []}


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