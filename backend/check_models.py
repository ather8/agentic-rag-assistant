from sqlalchemy import func, select

from app.config import settings
from app.db import SessionLocal, init_db
from app.models import Chunk, Document


def one_hot(i: int) -> list[float]:
    """A fake embedding: all zeros except position i."""
    v = [0.0] * settings.embedding_dim
    v[i] = 1.0
    return v


init_db()

with SessionLocal() as session:
    doc = Document(filename="demo.txt", content_type="text/plain", n_chunks=2)
    doc.chunks = [
        Chunk(chunk_index=0, content="a chunk about cats", embedding=one_hot(0)),
        Chunk(chunk_index=1, content="a chunk about cars", embedding=one_hot(1)),
    ]
    session.add(doc)
    session.commit()
    doc_id = doc.id

    # Nearest chunks to a query vector that equals the "cars" embedding
    distance = Chunk.embedding.cosine_distance(one_hot(1))
    rows = session.execute(select(Chunk.content, distance).order_by(distance).limit(2)).all()
    for content, d in rows:
        print(f"distance {d:.3f}  {content}")

    # Deleting the document should delete its chunks too (ON DELETE CASCADE)
    session.delete(doc)
    session.commit()
    left = session.scalar(select(func.count()).select_from(Chunk).where(Chunk.document_id == doc_id))
    print("chunks left after deleting the document:", left)