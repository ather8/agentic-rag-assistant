import asyncio
from contextlib import nullcontext

from mcp import Client

from app.ingest import ingest_document
from app.mcp_server import build_server


def call(session, embedder, tool, arguments=None, budget=16 * 1024):
    server = build_server(lambda: nullcontext(session), lambda: embedder, budget)

    async def run():
        async with Client(server) as client:
            names = {t.name for t in (await client.list_tools()).tools}
            return names, await client.call_tool(tool, arguments or {})

    return asyncio.run(run())


def test_exposes_only_the_two_read_only_tools(session, embedder):
    names, _ = call(session, embedder, "list_documents")
    assert names == {"search_documents", "list_documents"}


def test_search_returns_numbered_untrusted_passages(session, embedder):
    ingest_document(session, embedder, "fr.txt", "text/plain", b"Paris is the capital of France.")
    _, result = call(session, embedder, "search_documents", {"query": "capital of France"})
    text = result.content[0].text
    assert not result.is_error
    assert text.startswith('<passage n="1" source="fr.txt">')
    assert "Paris is the capital" in text


def test_search_with_nothing_stored(session, embedder):
    _, result = call(session, embedder, "search_documents", {"query": "anything"})
    assert result.content[0].text == "No passages found."


def test_blank_query_is_an_error(session, embedder):
    _, result = call(session, embedder, "search_documents", {"query": "   "})
    assert result.is_error
    assert "query must be 1 to 2000 characters" in result.content[0].text


def test_list_documents(session, embedder):
    ingest_document(session, embedder, "fr.txt", "text/plain", b"Paris is the capital of France.")
    _, result = call(session, embedder, "list_documents")
    assert result.structured_content["documents"][0]["filename"] == "fr.txt"
    assert result.structured_content["truncated"] is False


def test_long_document_list_is_cut_and_marked(session, embedder):
    for i in range(20):
        ingest_document(session, embedder, f"doc{i}.txt", "text/plain", f"Text {i}.".encode())
    _, result = call(session, embedder, "list_documents", budget=500)
    listed = result.structured_content
    assert listed["truncated"] is True
    assert len(listed["documents"]) + listed["cut"]["documents"] == 20
    assert len(result.content[0].text.encode()) <= 500


def test_internal_failure_does_not_leak_the_exception_text(session, embedder):
    class Broken:
        def embed_query(self, text):
            raise RuntimeError("password=hunter2 at db.internal")

    _, result = call(session, Broken(), "search_documents", {"query": "x"})
    text = result.content[0].text
    assert result.is_error
    assert "hunter2" not in text and "db.internal" not in text


def test_long_results_are_cut_and_marked(session, embedder):
    for i in range(6):
        body = (f"Topic {i} is described here. " * 20).encode()
        ingest_document(session, embedder, f"doc{i}.txt", "text/plain", body)
    args = {"query": "Topic", "top_k": 20}
    _, result = call(session, embedder, "search_documents", args, budget=1500)
    text = result.content[0].text
    assert text.startswith('<passage n="1"')
    assert len(text.encode()) < 1500 + 200
    assert "left out: size limit" in text
