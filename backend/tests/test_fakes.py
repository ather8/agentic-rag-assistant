import math

from tests.fakes import DIM, FakeEmbedder


def dot(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


def test_vectors_have_right_size_and_unit_length():
    vec = FakeEmbedder().embed_query("hello world")
    assert len(vec) == DIM
    assert math.isclose(dot(vec, vec), 1.0, rel_tol=1e-9)


def test_same_text_gives_same_vector():
    e = FakeEmbedder()
    assert e.embed_query("Paris is in France") == e.embed_query("Paris is in France")


def test_passage_and_query_use_the_same_space():
    e = FakeEmbedder()
    assert e.embed_passages(["abc def"])[0] == e.embed_query("abc def")


def test_related_text_scores_higher_than_unrelated():
    e = FakeEmbedder()
    q = e.embed_query("what is the capital of France")
    related, unrelated = e.embed_passages(
        ["Paris is the capital of France", "Python is a programming language"]
    )
    assert dot(q, related) > dot(q, unrelated)


def test_arabic_words_are_tokenised():
    e = FakeEmbedder()
    q = e.embed_query("ما هي عاصمة مصر")
    related, unrelated = e.embed_passages(["القاهرة هي عاصمة مصر", "Python is a language"])
    assert dot(q, related) > dot(q, unrelated)


def test_empty_text_is_still_a_valid_unit_vector():
    vec = FakeEmbedder().embed_query("   ")
    assert all(math.isfinite(x) for x in vec)
    assert math.isclose(dot(vec, vec), 1.0)