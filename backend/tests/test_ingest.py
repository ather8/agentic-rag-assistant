import pytest
from sqlalchemy import func, select

from app.ingest import ingest_document
from app.models import Chunk, Document
from app.parsing import UnsupportedFileType
from tests.test_parsing import make_pdf


def count(session, model) -> int:
    return session.scalar(select(func.count()).select_from(model))


def test_txt_is_stored_with_chunks(session, embedder):
    doc = ingest_document(session, embedder, "notes.txt", "text/plain", b"Paris is in France.")
    assert doc.id is not None
    assert doc.n_chunks == 1
    chunk = session.scalars(select(Chunk)).one()
    assert chunk.document_id == doc.id
    assert chunk.page is None
    assert chunk.chunk_index == 0
    assert chunk.content == "Paris is in France."
    assert len(chunk.embedding) == embedder.dim


def test_long_text_is_split_and_indexed_in_order(session, embedder):
    text = " ".join(f"Sentence number {i} talks about topic {i}." for i in range(80))
    doc = ingest_document(session, embedder, "long.txt", "text/plain", text.encode())
    chunks = session.scalars(select(Chunk).order_by(Chunk.chunk_index)).all()
    assert doc.n_chunks == len(chunks) > 1
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))


def test_pdf_chunks_keep_their_page_number(session, embedder):
    data = make_pdf(["Cats purr softly", "Rockets burn fuel"])
    ingest_document(session, embedder, "a.pdf", "application/pdf", data)
    by_page = {c.page: c.content for c in session.scalars(select(Chunk))}
    assert by_page == {1: "Cats purr softly", 2: "Rockets burn fuel"}


def test_arabic_text_is_stored(session, embedder):
    text = "القاهرة هي عاصمة مصر."
    ingest_document(session, embedder, "ar.txt", "text/plain", text.encode("utf-8"))
    assert session.scalars(select(Chunk.content)).one() == text


def test_ingested_chunks_can_be_retrieved(session, embedder):
    ingest_document(session, embedder, "a.txt", "text/plain", b"Paris is the capital of France.")
    ingest_document(session, embedder, "b.txt", "text/plain", b"Python is a programming language.")
    distance = Chunk.embedding.cosine_distance(embedder.embed_query("capital of France"))
    best = session.scalars(select(Chunk).order_by(distance).limit(1)).one()
    assert best.document.filename == "a.txt"


def test_filename_path_is_stripped(session, embedder):
    doc = ingest_document(session, embedder, "C:\\Users\\me\\notes.txt", None, b"hello there")
    assert doc.filename == "notes.txt"


def test_unsupported_type_leaves_database_empty(session, embedder):
    with pytest.raises(UnsupportedFileType):
        ingest_document(session, embedder, "x.docx", None, b"data")
    assert count(session, Document) == 0


def test_embedding_failure_leaves_database_empty(session, embedder):
    def boom(texts):
        raise RuntimeError("model crashed")

    embedder.embed_passages = boom
    with pytest.raises(RuntimeError):
        ingest_document(session, embedder, "a.txt", "text/plain", b"hello there")
    assert count(session, Document) == 0
    assert count(session, Chunk) == 0


def test_deleting_document_removes_its_chunks(session, embedder):
    doc = ingest_document(session, embedder, "a.txt", "text/plain", b"hello there")
    session.delete(doc)
    session.commit()
    assert count(session, Chunk) == 0