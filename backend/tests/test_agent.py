import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from app.agent import build_agent
from app.generation import NO_ANSWER, SYSTEM_PROMPT


class RecordingModel(GenericFakeChatModel):
    """Scripted replies, and remembers what the graph sent."""

    seen: list = []

    def _generate(self, messages, *args, **kwargs):
        self.seen.append(messages)
        return super()._generate(messages, *args, **kwargs)


def run(reply):
    model = RecordingModel(messages=iter([AIMessage(reply)]))
    result = build_agent(model).invoke({"messages": [HumanMessage("What is RAG?")]})
    return model, result["messages"]


def test_returns_model_answer_with_citation():
    _, messages = run("Retrieval-augmented generation [1].")
    assert [m.type for m in messages] == ["human", "ai"]
    assert messages[-1].text == "Retrieval-augmented generation [1]."


def test_system_prompt_is_sent_but_not_stored():
    model, messages = run("ok")
    assert model.seen[0][0] == SystemMessage(SYSTEM_PROMPT)
    assert not any(m.type == "system" for m in messages)


@pytest.mark.parametrize("reply", ["", "   \n"])
def test_empty_reply_becomes_the_refusal(reply):
    _, messages = run(reply)
    assert [m.type for m in messages] == ["human", "ai"]
    assert messages[-1].text == NO_ANSWER