import re
from collections.abc import Callable
from dataclasses import dataclass

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, SystemMessage, ToolMessage
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.graph.state import CompiledStateGraph

from app.generation import (
    NO_ANSWER,
    SYSTEM_PROMPT,
    GenerationError,
    format_passage,
    is_refusal,
)
from app.retrieval import RetrievedChunk
from app.toolkit import wrap_untrusted
from app.web_fetch import FetchError, Page, fetch_url

AGENT_PROMPT = SYSTEM_PROMPT + (
    "\nBefore you answer, get passages by calling search_documents, "
    "or fetch_page for a URL that the user gave."
)
MAX_TOOL_CALLS = 3
MAX_PAGE_CHARS = 4000


def _tool(name: str, description: str, argument: str) -> dict:
    parameters = {
        "type": "object",
        "properties": {argument: {"type": "string"}},
        "required": [argument],
    }
    function = {"name": name, "description": description, "parameters": parameters}
    return {"type": "function", "function": function}


SEARCH_TOOL = _tool(
    "search_documents",
    "Search the user's uploaded documents. Returns numbered passages.",
    "query",
)
FETCH_TOOL = _tool(
    "fetch_page",
    "Read a web page whose URL appears in the user's question.",
    "url",
)


@dataclass(frozen=True)
class WebPassage:
    """A fetched page, cited with [n] like a document passage."""

    url: str
    content: str
    page = None

    @property
    def filename(self) -> str:
        return self.url

    @property
    def chunk_id(self) -> str:
        return self.url
    

class ModelError(GenerationError):
    """The chat model call failed (safe to show a user)."""

    def __init__(self, busy: bool):
        self.busy = busy  # True when the provider is rate limiting
        reason = "is busy, try again later" if busy else "request failed"
        super().__init__(f"The language model {reason}.")


Search = Callable[[str], list[RetrievedChunk]]
Fetch = Callable[[str], Page]


def urls_in(text: str) -> set[str]:
    urls = set()
    for url in re.findall(r"https?://[^\s<>\"']+", text):
        url = url.rstrip(".,;:!?\u060c\u061b\u061f")  # includes Arabic punctuation
        while url.endswith(")") and url.count(")") > url.count("("):
            url = url[:-1]
        urls.add(url)
    return urls


def _allowed_urls(messages: list) -> set[str]:
    # Only what the user typed: a document or page must not choose what gets fetched,
    # or it could leak data by putting it in the URL
    return set().union(*(urls_in(m.text) for m in messages if m.type == "human"))


class AgentState(MessagesState):
    passages: list[RetrievedChunk | WebPassage]  # position + 1 is the [n] number


def build_agent(
    model: BaseChatModel, search: Search, fetch: Fetch = fetch_url
) -> CompiledStateGraph:
    def call_model(state: AgentState) -> dict:
        tools = [SEARCH_TOOL]
        if _allowed_urls(state["messages"]):
            tools.append(FETCH_TOOL)
        messages = [SystemMessage(AGENT_PROMPT), *state["messages"]]
        try:
            reply = model.bind_tools(tools).invoke(messages)
        except Exception as exc:
            # Provider details stay out of the message: they may contain request data
            raise ModelError(busy=getattr(exc, "status_code", None) == 429) from exc
        return {"messages": [reply]}

    def run_tools(state: AgentState) -> dict:
        passages = list(state.get("passages", []))
        allowed = _allowed_urls(state["messages"])

        def numbered(found: list) -> str:
            blocks = []
            for passage in found:
                # A passage found twice keeps its first number
                ids = [p.chunk_id for p in passages]
                if passage.chunk_id not in ids:
                    passages.append(passage)
                    ids.append(passage.chunk_id)
                blocks.append(format_passage(ids.index(passage.chunk_id) + 1, passage))
            return "\n\n".join(blocks) or "No passages found."

        def run(name: str, args: dict) -> tuple[str, str]:
            """The tool output and its status."""
            query, url = args.get("query"), args.get("url")
            if name == "search_documents" and isinstance(query, str):
                return numbered(search(query[:2000])), "ok"
            if name != "fetch_page" or not isinstance(url, str):
                return "Invalid tool call.", "error"
            if url not in allowed:
                return "Only URLs from the user's question can be fetched.", "error"
            try:
                page = fetch(url)
            except FetchError as exc:
                return str(exc), "error"
            text = page.text[:MAX_PAGE_CHARS]
            return numbered([WebPassage(page.url, text)] if text else []), "ok"

        results = []
        for call in state["messages"][-1].tool_calls:
            output, status = run(call["name"], call["args"])
            wrapped = wrap_untrusted(call["name"], output, status=status)
            results.append(ToolMessage(wrapped, tool_call_id=call["id"]))
        return {"messages": results, "passages": passages}

    def refuse(state: AgentState) -> dict:
        # Same id as the rejected reply, so add_messages replaces it
        return {"messages": [AIMessage(NO_ANSWER, id=state["messages"][-1].id)]}

    def route(state: AgentState) -> str:
        reply = state["messages"][-1]
        if reply.tool_calls:
            used = sum(m.type == "tool" for m in state["messages"])
            return "tools" if used + len(reply.tool_calls) <= MAX_TOOL_CALLS else "refuse"
        text = reply.text.strip()
        # No passages means the answer cannot have come from the documents
        if not text or not state.get("passages") or is_refusal(text):
            return "refuse"
        return END

    graph = StateGraph(AgentState)
    graph.add_node("model", call_model)
    graph.add_node("tools", run_tools)
    graph.add_node("refuse", refuse)
    graph.add_edge(START, "model")
    graph.add_conditional_edges("model", route, ["tools", "refuse", END])
    graph.add_edge("tools", "model")
    graph.add_edge("refuse", END)
    return graph.compile()