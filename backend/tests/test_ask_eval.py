from app.evaluation import Question, load_questions
from app.generation import is_refusal
from app.retrieval import RetrievedChunk
from evaluation.run_agent_eval import HERE, score
from evaluation.run_ask_eval import to_record


def question() -> Question:
    return next(q for q in load_questions(HERE / "questions.jsonl") if q.answerable)


def test_brackets_inside_quoted_text_are_not_counted_as_citations():
    q = question()
    record = to_record(q, [RetrievedChunk(1, 1, q.file, 1, 0, "see reference [42]", 0.9)])
    assert record["cited"] == [1]
    assert score(q, record)["citations_ok"]


def test_no_passages_is_a_refusal():
    assert is_refusal(to_record(question(), [])["answer"])
