from sqlalchemy import func, select

from app.models import Chunk, Document


def test_session_starts_empty(session):
    assert session.scalar(select(func.count()).select_from(Document)) == 0


def test_nearest_chunk_is_the_related_one(session, embedder):
    texts = ["Paris is the capital of France", "Python is a programming language"]
    doc = Document(filename="t.txt", content_type="text/plain", n_chunks=2)
    doc.chunks = [
        Chunk(chunk_index=i, page=None, content=t, embedding=v)
        for i, (t, v) in enumerate(zip(texts, embedder.embed_passages(texts), strict=True))
    ]
    session.add(doc)
    session.commit()

    distance = Chunk.embedding.cosine_distance(embedder.embed_query("capital of France"))
    best = session.scalars(select(Chunk).order_by(distance).limit(1)).one()
    assert best.content == texts[0]


def test_ids_restart_between_tests(session):
    doc = Document(filename="x.txt", content_type="text/plain")
    session.add(doc)
    session.commit()
    assert doc.id == 1