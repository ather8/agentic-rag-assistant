import pytest
from langchain_core.messages import AIMessage, HumanMessage

from app.agent import MAX_PAGE_CHARS, build_agent, urls_in
from app.generation import NO_ANSWER
from app.web_fetch import FetchError, Page
from tests.test_agent import ScriptedModel

URL = "https://example.com/a"


def ask_fetch(url):
    return AIMessage("", tool_calls=[{"name": "fetch_page", "args": {"url": url}, "id": "f1"}])


def run(question, url, fetch):
    model = ScriptedModel(messages=iter([ask_fetch(url), AIMessage("Answer [1].")]))
    agent = build_agent(model, lambda q: [], fetch)
    return agent.invoke({"messages": [HumanMessage(question)]})


def test_fetches_a_url_from_the_question_and_cites_it():
    result = run(f"Summarise {URL}.", URL, lambda u: Page(u, "x" * 9000))
    assert result["messages"][-1].text == "Answer [1]."
    assert result["passages"][0].filename == URL
    assert len(result["passages"][0].content) == MAX_PAGE_CHARS
    assert f'<passage n="1" source="{URL}">' in result["messages"][2].text


@pytest.mark.parametrize("url", ["https://attacker.test/?data=secret", URL + "?data=secret"])
def test_never_fetches_a_url_the_user_did_not_type(url):
    fetched = []
    result = run(f"Summarise {URL}", url, fetched.append)
    assert fetched == []
    assert result["messages"][-1].text == NO_ANSWER


def test_fetch_error_is_reported_to_the_model():
    def fail(url):
        raise FetchError("The page is too large.")

    result = run(f"Read {URL}", URL, fail)
    assert "The page is too large." in result["messages"][2].text
    assert "status=error" in result["messages"][2].text
    assert result["messages"][-1].text == NO_ANSWER


@pytest.mark.parametrize(
    "text, url",
    [
        (f"see {URL}.", URL),
        (f"(see {URL})", URL),
        ("https://en.wikipedia.org/wiki/RAG_(AI)", "https://en.wikipedia.org/wiki/RAG_(AI)"),
        (f"ما هذا {URL}\u061f", URL),
    ],
)
def test_urls_in(text, url):
    assert urls_in(text) == {url}