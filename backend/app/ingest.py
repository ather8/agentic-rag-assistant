from pathlib import PurePath

from sqlalchemy.orm import Session

from app.chunking import chunk_text
from app.embeddings import Embedder
from app.models import Chunk, Document
from app.parsing import NoTextError, parse_document


def ingest_document(
    session: Session,
    embedder: Embedder,
    filename: str,
    content_type: str | None,
    data: bytes,
) -> Document:
    """Parse, chunk, embed and store one uploaded file.

    Chunking is done per page so every chunk knows its page (for citations).
    Everything that can fail (parsing, embedding) happens before the database
    is touched, so a failed upload leaves nothing behind.
    """
    pieces: list[tuple[int | None, str]] = []
    for page, text in parse_document(filename, data):
        pieces.extend((page, chunk) for chunk in chunk_text(text))
    if not pieces:
        raise NoTextError("No text could be extracted.")

    vectors = embedder.embed_passages([text for _, text in pieces])

    document = Document(
        # Keep only the file name: browsers/clients may send a full path
        filename=PurePath(filename.replace("\\", "/")).name[:255],
        content_type=content_type,
        n_chunks=len(pieces),
    )
    document.chunks = [
        Chunk(chunk_index=i, page=page, content=text, embedding=vector)
        for i, ((page, text), vector) in enumerate(zip(pieces, vectors, strict=True))
    ]
    session.add(document)
    try:
        session.commit()
    except Exception:
        session.rollback()
        raise
    return document