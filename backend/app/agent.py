from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, SystemMessage
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.graph.state import CompiledStateGraph

from app.generation import NO_ANSWER, SYSTEM_PROMPT


def build_agent(model: BaseChatModel) -> CompiledStateGraph:
    """Smallest useful graph: ask the model, and never return an empty answer."""

    def call_model(state: MessagesState) -> dict:
        # The system prompt is added per call, not stored in the state
        reply = model.invoke([SystemMessage(SYSTEM_PROMPT), *state["messages"]])
        return {"messages": [reply]}

    def refuse(state: MessagesState) -> dict:
        # Same id as the empty reply, so add_messages replaces it instead of appending
        return {"messages": [AIMessage(NO_ANSWER, id=state["messages"][-1].id)]}

    def route(state: MessagesState) -> str:
        return END if state["messages"][-1].text.strip() else "refuse"

    graph = StateGraph(MessagesState)
    graph.add_node("model", call_model)
    graph.add_node("refuse", refuse)
    graph.add_edge(START, "model")
    graph.add_conditional_edges("model", route, ["refuse", END])
    graph.add_edge("refuse", END)
    return graph.compile()