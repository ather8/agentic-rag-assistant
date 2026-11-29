import pytest

from app.chunking import chunk_text, split_sentences


def test_empty_text_gives_no_chunks():
    assert chunk_text("") == []
    assert chunk_text("  \n\n  ") == []


def test_short_text_is_a_single_chunk():
    assert chunk_text("Hello world. Second sentence.") == ["Hello world. Second sentence."]


def test_whitespace_is_normalised():
    assert split_sentences("Hello   world.\nNext   one.") == ["Hello world.", "Next one."]


def test_blank_line_separates_paragraphs():
    assert split_sentences("First paragraph without a period\n\nSecond paragraph") == [
        "First paragraph without a period",
        "Second paragraph",
    ]


def test_arabic_question_mark_ends_a_sentence():
    assert split_sentences("ما هي عاصمة فرنسا؟ باريس هي العاصمة.") == [
        "ما هي عاصمة فرنسا؟",
        "باريس هي العاصمة.",
    ]


def test_chunks_never_exceed_max_chars():
    text = " ".join(f"Sentence number {i} is right here." for i in range(200))
    chunks = chunk_text(text, max_chars=200, overlap_chars=40)
    assert len(chunks) > 1
    assert all(len(c) <= 200 for c in chunks)


def test_every_sentence_lands_in_some_chunk():
    sentences = [f"Sentence number {i:03d} ends here." for i in range(50)]
    chunks = chunk_text(" ".join(sentences), max_chars=120, overlap_chars=30)
    for sentence in sentences:
        assert any(sentence in chunk for chunk in chunks)


def test_overlap_repeats_the_last_sentence_in_the_next_chunk():
    sentences = [f"Sentence number {i:03d} ends here." for i in range(10)]  # 30 chars each
    chunks = chunk_text(" ".join(sentences), max_chars=70, overlap_chars=35)
    assert len(chunks) > 2
    for before, after in zip(chunks, chunks[1:], strict=False):
        assert after.startswith(split_sentences(before)[-1])


def test_zero_overlap_means_chunks_do_not_repeat_sentences():
    sentences = [f"Sentence number {i:03d} ends here." for i in range(10)]
    chunks = chunk_text(" ".join(sentences), max_chars=70, overlap_chars=0)
    seen = [s for chunk in chunks for s in split_sentences(chunk)]
    assert seen == sentences


def test_sentence_longer_than_max_is_split_on_words():
    text = "word " * 500
    chunks = chunk_text(text, max_chars=100, overlap_chars=0)
    assert all(len(c) <= 100 for c in chunks)
    assert " ".join(chunks).split() == ["word"] * 500


def test_single_giant_word_is_sliced():
    chunks = chunk_text("x" * 1000, max_chars=300, overlap_chars=0)
    assert [len(c) for c in chunks] == [300, 300, 300, 100]


def test_arabic_text_is_chunked_too():
    text = " ".join(f"هذه هي الجملة رقم {i} في المستند." for i in range(100))
    chunks = chunk_text(text, max_chars=150, overlap_chars=30)
    assert len(chunks) > 1
    assert all(len(c) <= 150 for c in chunks)


def test_invalid_parameters_are_rejected():
    with pytest.raises(ValueError):
        chunk_text("text", max_chars=0)
    with pytest.raises(ValueError):
        chunk_text("text", max_chars=100, overlap_chars=100)
    with pytest.raises(ValueError):
        chunk_text("text", max_chars=100, overlap_chars=-1)