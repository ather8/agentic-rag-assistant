from collections.abc import Iterator
from contextlib import asynccontextmanager
from datetime import datetime
from functools import lru_cache
from typing import Annotated

from fastapi import Depends, FastAPI, File, HTTPException, UploadFile, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import SessionLocal, init_db
from app.embeddings import Embedder, get_embedder
from app.generation import GenerationError, Generator, build_generator
from app.ingest import ingest_document
from app.models import Chunk, Document
from app.parsing import ParseError, UnsupportedFileType
from app.retrieval import retrieve

SNIPPET_CHARS = 200


@lru_cache
def get_generator_dep() -> Generator:
    return build_generator(settings)


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    get_generator_dep()  # fail at startup, not on the first question, if the config is wrong
    yield


app = FastAPI(title="Agentic RAG Assistant", lifespan=lifespan)


def get_session() -> Iterator[Session]:
    with SessionLocal() as session:
        yield session


def get_embedder_dep() -> Embedder:
    return get_embedder()


SessionDep = Annotated[Session, Depends(get_session)]
EmbedderDep = Annotated[Embedder, Depends(get_embedder_dep)]
GeneratorDep = Annotated[Generator, Depends(get_generator_dep)]


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    filename: str
    content_type: str | None
    n_chunks: int
    created_at: datetime


class AskRequest(BaseModel):
    question: str = Field(max_length=2000)
    top_k: int = Field(default=5, ge=1, le=20)

    @field_validator("question")
    @classmethod
    def not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("question must not be blank")
        return value


class SourceOut(BaseModel):
    n: int  # the [n] number used in the answer
    chunk_id: int
    filename: str
    page: int | None
    score: float
    snippet: str
    cited: bool  # True if the answer actually cites this passage


class AskResponse(BaseModel):
    answer: str
    grounded: bool
    sources: list[SourceOut]


class ChunkOut(BaseModel):
    chunk_id: int
    document_id: int
    filename: str
    page: int | None
    chunk_index: int
    content: str


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/documents", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
def upload_document(
    file: Annotated[UploadFile, File()], session: SessionDep, embedder: EmbedderDep
) -> Document:
    # Plain `def` endpoints run in a thread pool, so slow embedding does not block the server.
    limit = settings.max_upload_bytes
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"File is larger than {limit} bytes.")
    try:
        return ingest_document(
            session, embedder, file.filename or "upload", file.content_type, data
        )
    except UnsupportedFileType as exc:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, str(exc)) from exc
    except ParseError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/documents", response_model=list[DocumentOut])
def list_documents(session: SessionDep) -> list[Document]:
    return list(session.scalars(select(Document).order_by(Document.id.desc())))


@app.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(document_id: int, session: SessionDep) -> None:
    document = session.get(Document, document_id)
    if document is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found.")
    session.delete(document)
    session.commit()


@app.post("/ask", response_model=AskResponse)
def ask(
    body: AskRequest, session: SessionDep, embedder: EmbedderDep, generator: GeneratorDep
) -> AskResponse:
    passages = retrieve(session, embedder, body.question, body.top_k)
    try:
        answer = generator.generate(body.question, passages)
    except GenerationError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc)) from exc

    cited = set(answer.cited)
    # Sources are returned even for a refusal: the evaluation needs to see what was retrieved.
    sources = [
        SourceOut(
            n=n,
            chunk_id=p.chunk_id,
            filename=p.filename,
            page=p.page,
            score=p.score,
            snippet=p.content[:SNIPPET_CHARS],
            cited=n in cited,
        )
        for n, p in enumerate(passages, start=1)
    ]
    return AskResponse(answer=answer.text, grounded=answer.grounded, sources=sources)


@app.get("/sources/{chunk_id}", response_model=ChunkOut)
def get_source(chunk_id: int, session: SessionDep) -> ChunkOut:
    row = session.execute(
        select(
            Chunk.id,
            Chunk.document_id,
            Document.filename,
            Chunk.page,
            Chunk.chunk_index,
            Chunk.content,
        )
        .join(Document, Document.id == Chunk.document_id)
        .where(Chunk.id == chunk_id)
    ).one_or_none()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Source not found.")
    return ChunkOut(
        chunk_id=row.id,
        document_id=row.document_id,
        filename=row.filename,
        page=row.page,
        chunk_index=row.chunk_index,
        content=row.content,
    )