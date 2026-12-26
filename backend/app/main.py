import csv
import logging
from collections.abc import Iterator
from contextlib import asynccontextmanager
from datetime import datetime
from functools import lru_cache
from io import StringIO
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, File, HTTPException, UploadFile, status
from fastapi.responses import Response
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import or_, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app import password_lockout
from app.agent import ModelError, WebPassage, build_agent
from app.auth import RequireApiKey
from app.config import settings
from app.db import SessionLocal, init_db
from app.embeddings import Embedder, get_embedder
from app.generation import (
    GenerationError,
    Generator,
    build_generator,
    cited_numbers,
    is_refusal,
    parse_citations,
)
from app.ingest import ingest_document
from app.llm import build_chat_model
from app.models import Chunk, Document, QueryHistory
from app.parsing import ParseError, UnsupportedFileType
from app.retrieval import retrieve
from app.upload_limit import LimitBodySize

SNIPPET_CHARS = 200
logger = logging.getLogger(__name__)


@lru_cache
def get_generator_dep() -> Generator:
    return build_generator(settings)


@lru_cache
def get_agent_model_dep() -> BaseChatModel | None:
    return build_chat_model(settings)


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    get_generator_dep()  # fail at startup, not on the first question, if the config is wrong
    yield


app = FastAPI(title="Agentic RAG Assistant", lifespan=lifespan)
# The last one added runs first: the key is checked before any of the body is read
app.add_middleware(LimitBodySize)
app.add_middleware(RequireApiKey)


def get_session() -> Iterator[Session]:
    with SessionLocal() as session:
        yield session


def get_embedder_dep() -> Embedder:
    return get_embedder()


SessionDep = Annotated[Session, Depends(get_session)]
EmbedderDep = Annotated[Embedder, Depends(get_embedder_dep)]
GeneratorDep = Annotated[Generator, Depends(get_generator_dep)]
AgentModelDep = Annotated[BaseChatModel | None, Depends(get_agent_model_dep)]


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


class AgentSourceOut(BaseModel):
    n: int  # the [n] number used in the answer
    kind: Literal["document", "web"]
    title: str  # filename, or the URL of a web page
    chunk_id: int | None  # None for web pages
    page: int | None
    snippet: str
    cited: bool


class AgentResponse(BaseModel):
    answer: str
    grounded: bool  # False when the agent declined to answer
    # Do all [n] in the answer point to real sources, with at least one? None if declined.
    # This does not prove that the source supports the claim.
    citations_ok: bool | None
    sources: list[AgentSourceOut]
    saved: bool = True  # False if query history could not be written


class QueryHistorySummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    question: str
    grounded: bool
    created_at: datetime


class QueryHistoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    question: str
    answer: str
    grounded: bool
    citations_ok: bool | None
    sources: list[AgentSourceOut]
    created_at: datetime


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


class LockoutOut(BaseModel):
    retry_after: int


# Used by the web server only: Next.js does not forward browsers to these.
@app.get("/auth/lockout", response_model=LockoutOut)
def get_password_lockout(session: SessionDep) -> LockoutOut:
    return LockoutOut(retry_after=password_lockout.retry_after(session))


@app.post("/auth/failures", response_model=LockoutOut)
def add_password_failure(session: SessionDep) -> LockoutOut:
    return LockoutOut(retry_after=password_lockout.record_failure(session))


@app.post("/agent/ask", response_model=AgentResponse)
def agent_ask(
    body: AskRequest, session: SessionDep, embedder: EmbedderDep, model: AgentModelDep
) -> AgentResponse:
    if model is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Agent mode is not configured.")

    def search(query: str):
        return retrieve(session, embedder, query, body.top_k)

    try:
        result = build_agent(model, search).invoke({"messages": [HumanMessage(body.question)]})
    except ModelError as exc:
        code = 503 if exc.busy else 502
        raise HTTPException(code, str(exc)) from exc

    answer = result["messages"][-1].text.strip()
    passages = result.get("passages", [])
    grounded = not is_refusal(answer)
    cited = set(parse_citations(answer, len(passages))) if grounded else set()
    numbers = cited_numbers(answer)
    sources = []
    for n, p in enumerate(passages, start=1):
        web = isinstance(p, WebPassage)
        sources.append(
            AgentSourceOut(
                n=n,
                kind="web" if web else "document",
                title=p.filename,
                chunk_id=None if web else p.chunk_id,
                page=p.page,
                snippet=p.content[:SNIPPET_CHARS],
                cited=n in cited,
            )
        )
    response = AgentResponse(
        answer=answer,
        grounded=grounded,
        citations_ok=bool(numbers) and numbers == cited if grounded else None,
        sources=sources,
    )
    history_item = QueryHistory(
        question=body.question,
        answer=response.answer,
        grounded=response.grounded,
        citations_ok=response.citations_ok,
        sources=[source.model_dump() for source in response.sources],
    )
    try:
        session.add(history_item)
        session.commit()
    except SQLAlchemyError as exc:
        session.rollback()
        # Only the type: the message can contain the question and the answer
        logger.error("Could not save query history (%s).", type(exc).__name__)
        response.saved = False
    return response


@app.get("/history", response_model=list[QueryHistorySummaryOut])
def list_query_history(
    session: SessionDep, limit: int = 20, offset: int = 0, q: str | None = None
) -> list[QueryHistory]:
    if not 1 <= limit <= 100:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "limit must be between 1 and 100.")
    if offset < 0:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "offset must not be negative.")

    statement = select(QueryHistory)
    search_term = (q or "").strip()
    if len(search_term) > 200:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "q must be 200 characters or fewer.")
    if search_term:
        statement = statement.where(
            or_(
                QueryHistory.question.icontains(search_term, autoescape=True),
                QueryHistory.answer.icontains(search_term, autoescape=True),
            )
        )

    return list(
        session.scalars(
            statement.order_by(QueryHistory.created_at.desc(), QueryHistory.id.desc())
            .offset(offset)
            .limit(limit)
        )
    )


@app.get("/history/export")
def export_query_history(session: SessionDep, q: str | None = None) -> Response:
    """Export matching workspace history as a spreadsheet-safe CSV file."""
    search_term = (q or "").strip()
    if len(search_term) > 200:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "q must be 200 characters or fewer.")

    statement = select(QueryHistory)
    if search_term:
        statement = statement.where(
            or_(
                QueryHistory.question.icontains(search_term, autoescape=True),
                QueryHistory.answer.icontains(search_term, autoescape=True),
            )
        )
    items = list(session.scalars(
        statement.order_by(QueryHistory.created_at.desc(), QueryHistory.id.desc()).limit(5001)
    ))
    if len(items) > 5000:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                            "This export exceeds 5,000 entries. Narrow your search and try again.")

    def safe_cell(value: object) -> str:
        text = "" if value is None else str(value)
        # Prevent spreadsheet applications from interpreting imported text as formulas.
        return "'" + text if text.lstrip().startswith(("=", "+", "-", "@", "\t", "\r")) else text

    output = StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["created_at", "question", "answer", "grounded", "citations_ok", "sources"])
    for item in items:
        writer.writerow([
            safe_cell(item.created_at.isoformat() if item.created_at else ""),
            safe_cell(item.question), safe_cell(item.answer), item.grounded,
            item.citations_ok,
            safe_cell(__import__("json").dumps(item.sources or [], ensure_ascii=False)),
        ])
    return Response(
        content="\ufeff" + output.getvalue(), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="agentic-rag-query-history.csv"',
                 "Cache-Control": "no-store"},
    )


@app.get("/history/{history_id}", response_model=QueryHistoryOut)
def get_query_history(history_id: int, session: SessionDep) -> QueryHistory:
    item = session.get(QueryHistory, history_id)
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "History item not found.")
    return item


@app.delete("/history/{history_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_query_history(history_id: int, session: SessionDep) -> None:
    item = session.get(QueryHistory, history_id)
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "History item not found.")
    session.delete(item)
    session.commit()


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
