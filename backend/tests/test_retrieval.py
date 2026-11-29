import pytest

from app.ingest import ingest_document
from app.retrieval import retrieve
from tests.test_parsing import make_pdf


def add(session, embedder, name, text):
    return ingest_document(session, embedder, name, "text/plain", text.encode("utf-8"))


def test_best_match_comes_first_with_filename(session, embedder):
    add(session, embedder, "france.txt", "Paris is the capital of France.")
    add(session, embedder, "python.txt", "Python is a programming language.")
    results = retrieve(session, embedder, "What is the capital of France?")
    assert [r.filename for r in results] == ["france.txt", "python.txt"]
    assert results[0].score > results[1].score


def test_identical_text_scores_about_one(session, embedder):
    add(session, embedder, "a.txt", "Cats purr softly.")
    (result,) = retrieve(session, embedder, "Cats purr softly.")
    assert result.score == pytest.approx(1.0, abs=1e-4)


def test_scores_are_sorted_descending(session, embedder):
    for i, text in enumerate(["red apples", "green apples grow", "blue ocean waves"]):
        add(session, embedder, f"{i}.txt", text)
    scores = [r.score for r in retrieve(session, embedder, "apples", top_k=3)]
    assert scores == sorted(scores, reverse=True)


def test_top_k_limits_results(session, embedder):
    for i in range(4):
        add(session, embedder, f"{i}.txt", f"document number {i}")
    assert len(retrieve(session, embedder, "document", top_k=2)) == 2


def test_pdf_page_is_returned(session, embedder):
    data = make_pdf(["Cats purr softly", "Rockets burn fuel"])
    ingest_document(session, embedder, "a.pdf", "application/pdf", data)
    (best,) = retrieve(session, embedder, "rockets fuel", top_k=1)
    assert best.page == 2
    assert best.content == "Rockets burn fuel"


def test_arabic_question_finds_arabic_passage(session, embedder):
    add(session, embedder, "ar.txt", "القاهرة هي عاصمة مصر.")
    add(session, embedder, "en.txt", "Python is a programming language.")
    (best,) = retrieve(session, embedder, "ما هي عاصمة مصر؟", top_k=1)
    assert best.filename == "ar.txt"


def test_empty_database_returns_nothing(session, embedder):
    assert retrieve(session, embedder, "anything") == []


def test_blank_question_returns_nothing(session, embedder):
    add(session, embedder, "a.txt", "hello there")
    assert retrieve(session, embedder, "   ") == []


def test_top_k_must_be_positive(session, embedder):
    with pytest.raises(ValueError):
        retrieve(session, embedder, "x", top_k=0)