# Agentic RAG Assistant

[![CI](https://github.com/ather8/agentic-rag-assistant/actions/workflows/ci.yml/badge.svg)](https://github.com/ather8/agentic-rag-assistant/actions/workflows/ci.yml)

Upload documents (`.txt`, `.md`, `.pdf`), ask questions, and get answers with numbered
citations that point back to the exact passage and page. Supports English and Arabic.

**Status:** Week 2 of a six-week build. The RAG backend works locally. The agent layer,
web UI, evaluation suite and deployment are still to come.

## How it works

1. **Ingest**: parse the file, split it into chunks per page, embed each chunk with
   `intfloat/multilingual-e5-small` (384 dimensions), store in Postgres with pgvector.
2. **Retrieve**: embed the question, find the nearest chunks by cosine similarity (HNSW index).
3. **Generate**: answer only from the numbered passages and cite them as `[n]`, or reply with a
   fixed "couldn't find this in the uploaded documents" message. Works without an API key
   (extractive mode, quotes the best passages) or with Gemini.

## Run locally

Needs Python 3.11+ and a Postgres database with the `pgvector` extension
(for example a free Neon project). Docker is optional (`docker-compose.yml` starts one).

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt -r requirements-ml.txt
copy .env.example .env      # then edit DATABASE_URL
python -m uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000/docs. The first upload downloads the embedding model (about 0.5 GB).

| Variable                         | Required  | Meaning                                                  |
| -------------------------------- | --------- | -------------------------------------------------------- |
| `DATABASE_URL`                   | yes       | `postgresql+psycopg2://user:password@host:5432/db`       |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | no        | set both to use Gemini; otherwise answers are extractive |
| `TEST_DATABASE_URL`              | for tests | a separate database, because tests empty its tables      |

## API

| Method | Path                  | Purpose                                                             |
| ------ | --------------------- | ------------------------------------------------------------------- |
| POST   | `/documents`          | upload a file (415 unsupported type, 422 unreadable, 413 too large) |
| GET    | `/documents`          | list documents                                                      |
| DELETE | `/documents/{id}`     | delete a document and its chunks                                    |
| POST   | `/ask`                | `{question, top_k}` returns `{answer, grounded, sources[]}`         |
| GET    | `/sources/{chunk_id}` | full text of a cited chunk                                          |
| GET    | `/health`             | liveness check                                                      |

## Tests

```powershell
cd backend
python -m pip install -r requirements-dev.txt
python -m pytest -v
ruff check .
```

Tests use a deterministic fake embedder, so they are fast and need no model download.
Database tests need `TEST_DATABASE_URL`; CI provides a pgvector Postgres container.

## Known limitations

- No authentication yet (planned security review in Week 5).
- Ingestion is synchronous; background jobs are planned.
- Scanned PDFs are not supported (no OCR). Arabic text extraction from PDFs can come out garbled.
- Gemini integration is implemented but has not been verified against the live API yet.
- Retrieval evaluation so far is small: 15 questions over one 5-page document
  (hit@1 0.82, hit@3 1.00; see `evaluation/results/`). e5 scores are compressed (unrelated
  text scores 0.70 to 0.77, correct passages 0.79 to 0.91), so a refusal cutoff is not
  trusted yet and will be calibrated on a larger set.
- Uploads are buffered by the server before the size check runs; use a proxy limit in production.
