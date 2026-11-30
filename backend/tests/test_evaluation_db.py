from app.evaluation import Question, evaluate
from app.ingest import ingest_document
from tests.test_parsing import make_pdf


def seed(session, embedder):
    data = make_pdf(["Cats purr softly", "Rockets burn fuel"])
    ingest_document(session, embedder, "a.pdf", "application/pdf", data)


def test_hit_rank_one_when_correct_page_is_best(session, embedder):
    seed(session, embedder)
    q = Question("1", "rockets fuel", "en", True, "a.pdf", (2,))
    (result,) = evaluate(session, embedder, [q])
    assert result.hit_rank == 1 and result.top_page == 2 and result.top_file == "a.pdf"


def test_hit_rank_two_when_correct_page_is_second(session, embedder):
    seed(session, embedder)
    q = Question("1", "rockets fuel", "en", True, "a.pdf", (1,))
    (result,) = evaluate(session, embedder, [q])
    assert result.hit_rank == 2


def test_no_hit_when_page_is_outside_top_k(session, embedder):
    seed(session, embedder)
    q = Question("1", "rockets fuel", "en", True, "a.pdf", (1,))
    (result,) = evaluate(session, embedder, [q], top_k=1)
    assert result.hit_rank is None


def test_empty_pages_accepts_any_page_of_the_file(session, embedder):
    seed(session, embedder)
    q = Question("1", "rockets fuel", "en", True, "a.pdf", ())
    (result,) = evaluate(session, embedder, [q])
    assert result.hit_rank == 1


def test_wrong_file_never_counts(session, embedder):
    seed(session, embedder)
    q = Question("1", "rockets fuel", "en", True, "other.pdf", (2,))
    (result,) = evaluate(session, embedder, [q])
    assert result.hit_rank is None


def test_unanswerable_has_score_but_no_rank(session, embedder):
    seed(session, embedder)
    q = Question("1", "rockets fuel", "en", False)
    (result,) = evaluate(session, embedder, [q])
    assert result.hit_rank is None and result.top_score is not None


def test_empty_database_gives_no_score(session, embedder):
    q = Question("1", "anything", "en", True, "a.pdf", ())
    (result,) = evaluate(session, embedder, [q])
    assert result.hit_rank is None and result.top_score is None