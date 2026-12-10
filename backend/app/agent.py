from collections.abc import Callable

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, SystemMessage, ToolMessage
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.graph.state import CompiledStateGraph

from app.generation import NO_ANSWER, SYSTEM_PROMPT, format_passage, is_refusal
from app.retrieval import RetrievedChunk

AGENT_PROMPT = SYSTEM_PROMPT + "\nGet passages by calling search_documents before you answer."
MAX_SEARCHES = 3
SEARCH_TOOL = {
    "type": "function",
    "function": {
        "name": "search_documents",
        "description": "Search the user's uploaded documents. Returns numbered passages.",
        "parameters": {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
        },
    },
}

Search = Callable[[str], list[RetrievedChunk]]


class AgentState(MessagesState):
    passages: list[RetrievedChunk]  # position + 1 is the [n] citation number


def build_agent(model: BaseChatModel, search: Search) -> CompiledStateGraph:
    model_with_tools = model.bind_tools([SEARCH_TOOL])

    def call_model(state: AgentState) -> dict:
        reply = model_with_tools.invoke([SystemMessage(AGENT_PROMPT), *state["messages"]])
        return {"messages": [reply]}

    def run_tools(state: AgentState) -> dict:
        passages = list(state.get("passages", []))
        results = []
        for call in state["messages"][-1].tool_calls:
            query = call["args"].get("query")
            if call["name"] != "search_documents" or not isinstance(query, str):
                content = "Invalid tool call."
            else:
                blocks = []
                for chunk in search(query[:2000]):
                    # A chunk found twice keeps its first number
                    ids = [p.chunk_id for p in passages]
                    if chunk.chunk_id not in ids:
                        passages.append(chunk)
                        ids.append(chunk.chunk_id)
                    blocks.append(format_passage(ids.index(chunk.chunk_id) + 1, chunk))
                content = "\n\n".join(blocks) or "No passages found."
            results.append(ToolMessage(content, tool_call_id=call["id"]))
        return {"messages": results, "passages": passages}

    def refuse(state: AgentState) -> dict:
        # Same id as the rejected reply, so add_messages replaces it
        return {"messages": [AIMessage(NO_ANSWER, id=state["messages"][-1].id)]}

    def route(state: AgentState) -> str:
        reply = state["messages"][-1]
        if reply.tool_calls:
            used = sum(m.type == "tool" for m in state["messages"])
            return "tools" if used + len(reply.tool_calls) <= MAX_SEARCHES else "refuse"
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