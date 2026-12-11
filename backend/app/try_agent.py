"""Manual check that a real model can drive the agent. Uses a made-up passage only."""

from langchain_core.messages import HumanMessage

from app.agent import build_agent
from app.config import settings
from app.llm import build_chat_model
from app.retrieval import RetrievedChunk


def fake_search(query: str) -> list[RetrievedChunk]:
    text = "The Zephyr-9 kettle has a warranty of 27 months."
    return [RetrievedChunk(1, 1, "kettle.txt", None, 0, text, 1.0)]


def main() -> None:
    model = build_chat_model(settings)
    if model is None:
        raise SystemExit("Set OPENROUTER_API_KEY and OPENROUTER_MODEL in backend/.env")
    question = "How long is the Zephyr-9 warranty?"
    result = build_agent(model, fake_search).invoke({"messages": [HumanMessage(question)]})
    for message in result["messages"]:
        calls = getattr(message, "tool_calls", None)
        print(f"{message.type}: {calls or message.text}")


if __name__ == "__main__":
    main()