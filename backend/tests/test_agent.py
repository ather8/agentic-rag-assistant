import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from app.agent import AGENT_PROMPT, MAX_TOOL_CALLS, build_agent
from app.generation import NO_ANSWER
from app.ingest import ingest_document
from app.retrieval import RetrievedChunk, retrieve


class ScriptedModel(GenericFakeChatModel):
    """Scripted replies, and remembers what the graph sent."""

    seen: list = []

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, *args, **kwargs):
        self.seen.append(messages)
        return super()._generate(messages, *args, **kwargs)


def chunk(chunk_id, content="text"):
    return RetrievedChunk(chunk_id, 1, "a.txt", None, 0, content, 0.9)


def ask_for(query, call_id="c1"):
    call = {"name": "search_documents", "args": {"query": query}, "id": call_id}
    return AIMessage("", tool_calls=[call])


def run(replies, search=lambda q: [chunk(7, "RAG retrieves text.")]):
    model = ScriptedModel(messages=iter(replies))
    result = build_agent(model, search).invoke({"messages": [HumanMessage("What is RAG?")]})
    return model, result


def test_searches_then_answers_with_citation():
    model, result = run([ask_for("RAG"), AIMessage("It retrieves text [1].")])
    assert [m.type for m in result["messages"]] == ["human", "ai", "tool", "ai"]
    assert '<passage n="1" source="a.txt">' in result["messages"][2].text
    assert result["messages"][-1].text == "It retrieves text [1]."
    assert [p.chunk_id for p in result["passages"]] == [7]
    assert model.seen[0][0] == SystemMessage(AGENT_PROMPT)


def test_numbers_stay_stable_across_searches():
    found = {"a": [chunk(1), chunk(2)], "b": [chunk(2), chunk(3)]}
    replies = [ask_for("a"), ask_for("b", "c2"), AIMessage("ok [3]")]
    _, result = run(replies, found.__getitem__)
    assert [p.chunk_id for p in result["passages"]] == [1, 2, 3]
    second = [m for m in result["messages"] if m.type == "tool"][1].text
    assert 'n="2"' in second and 'n="3"' in second and 'n="1"' not in second


@pytest.mark.parametrize(
    "replies",
    [
        [AIMessage("From my own memory.")],  # never searched
        [ask_for("x"), AIMessage("  ")],
        [ask_for("x"), AIMessage(NO_ANSWER.rstrip("."))],  # normalised to the exact string
    ],
)
def test_refusals(replies):
    _, result = run(replies)
    assert result["messages"][-1].text == NO_ANSWER


def test_search_limit_stops_the_loop():
    queries = []
    replies = [ask_for("again", f"c{i}") for i in range(MAX_TOOL_CALLS + 1)]
    _, result = run(replies, lambda q: queries.append(q) or [chunk(1)])
    assert len(queries) == MAX_TOOL_CALLS
    assert result["messages"][-1].text == NO_ANSWER
    assert not result["messages"][-1].tool_calls


def test_agent_with_real_retrieval(session, embedder):
    ingest_document(session, embedder, "fr.txt", "text/plain", b"Paris is the capital of France.")
    _, result = run(
        [ask_for("capital of France"), AIMessage("Paris [1].")],
        lambda q: retrieve(session, embedder, q),
    )
    assert result["passages"][0].filename == "fr.txt"