from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.embeddings import Embedder
from app.models import Chunk, Document


@dataclass(frozen=True)
class RetrievedChunk:
    chunk_id: int
    document_id: int
    filename: str
    page: int | None
    chunk_index: int
    content: str
    score: float  # cosine similarity: 1.0 = same direction, higher is closer


def retrieve(
    session: Session, embedder: Embedder, question: str, top_k: int = 5
) -> list[RetrievedChunk]:
    """Return the top_k chunks closest to the question, best first.

    The score is only comparable between chunks for the same embedding model.
    e5 scores are compressed into a narrow band, so do not treat a fixed score
    as "relevant"; any cutoff must be calibrated on real questions.
    """
    if top_k < 1:
        raise ValueError("top_k must be at least 1")
    if not question.strip():
        return []

    distance = Chunk.embedding.cosine_distance(embedder.embed_query(question))
    rows = session.execute(
        select(
            Chunk.id,
            Chunk.document_id,
            Document.filename,
            Chunk.page,
            Chunk.chunk_index,
            Chunk.content,
            distance.label("distance"),
        )
        .join(Document, Document.id == Chunk.document_id)
        .order_by(distance)
        .limit(top_k)
    ).all()

    return [
        RetrievedChunk(
            chunk_id=r.id,
            document_id=r.document_id,
            filename=r.filename,
            page=r.page,
            chunk_index=r.chunk_index,
            content=r.content,
            score=1.0 - float(r.distance),
        )
        for r in rows
    ]