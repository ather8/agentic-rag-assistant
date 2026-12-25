# Agentic RAG Assistant

[![CI](https://github.com/ather8/agentic-rag-assistant/actions/workflows/ci.yml/badge.svg)](https://github.com/ather8/agentic-rag-assistant/actions/workflows/ci.yml)

Upload documents (`.txt`, `.md`, `.pdf`), ask questions, and get answers with numbered
citations that point back to the exact passage and page. English and Arabic questions are
supported, including an Arabic question about an English document.

**Status:** Week 4 of a six-week build. Backend, tool-using agent, MCP server and a basic web
page work locally, behind a shared API key and a page password. The full answer-level
evaluation and deployment are still to come.

## How it works

1. **Ingest**: parse the file, split it into chunks per page, embed each chunk with
   `intfloat/multilingual-e5-small` (384 dimensions), store in Postgres with pgvector.
2. **Retrieve**: embed the question, find the nearest chunks by cosine similarity (HNSW index).
3. **Answer** in one of two ways:
   - `POST /ask`: retrieve once, then generate from the numbered passages. Works without an
     API key (extractive mode quotes the best passages) or with Gemini. This is the baseline
     the evaluation compares against.
   - `POST /agent/ask`: a [LangGraph](https://langchain-ai.github.io/langgraph/) agent. The
     model decides when to call `search_documents` (up to 3 tool calls per question), reads
     the numbered passages and answers with `[n]` citations, or returns a fixed
     "couldn't find this" message. If the question contains a URL, a second tool,
     `fetch_page`, can read that page.

### Safety rules in the agent

- **Passages are untrusted data.** Every tool result is wrapped in a block with a random
  per-call id, so text inside a document or web page cannot fake the end of the data or
  pose as instructions. The system prompt also tells the model never to follow them.
- **No answer without evidence.** If the agent never retrieved a passage, its answer is
  replaced by the refusal message.
- **`fetch_page` is limited.** It only opens URLs that you typed in the question, so a
  document cannot make the agent send data to a URL of its choosing. It also blocks private,
  loopback and link-local addresses (including through redirects and DNS tricks), allows only
  http(s) on the default ports, and limits size (1 MB), time and content type.
- **Errors are typed.** A model failure returns a short fixed sentence (`503` when the model
  is rate limited, `502` otherwise), never the provider's raw error.
- **Citations are checked, not proven.** `citations_ok` says whether every `[n]` in the answer
  points to a real source. It does not prove that the source supports the claim.

## MCP server

`backend/app/mcp_server.py` exposes two read-only tools over stdio: `search_documents` and
`list_documents`. Results are size-limited (16 KB) with an explicit "left out" note, and
internal errors never leak their text.

```powershell
cd backend
python -m app.mcp_server
```

It has been tested with the Python MCP client over stdio and in-memory. It has not been
tried with other clients, and it has no authentication, so run it only locally.

## Run locally

Needs Python 3.13 and a Postgres database with the `pgvector` extension (for example a free
Neon project). Docker is optional (`docker-compose.yml` starts one). The frontend needs Node 20.9+.

**Backend** (from the repo root):

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r backend\requirements.txt -r backend\requirements-ml.txt
copy backend\.env.example backend\.env      # then edit it and set API_KEY
cd backend
python -m uvicorn app.main:app --reload
```

Check it with http://127.0.0.1:8000/health. Every other path, including `/docs`, needs the
`X-API-Key` header (see [Access control](#access-control)). The first upload downloads the
embedding model (about 0.5 GB).

**Frontend** (second terminal, backend running):

```powershell
cd frontend
npm install
notepad .env.local      # set APP_PASSWORD and API_KEY
npm run dev
```

Open http://127.0.0.1:3000 and sign in with any user name and your `APP_PASSWORD`. The page lets you upload a document (`.txt`, `.md` or `.pdf`, up
to 10 MB) and ask questions about it. Next.js forwards two routes to the backend
(`BACKEND_URL`, default `http://127.0.0.1:8000`): `/api/agent/ask` for questions and
`/api/documents` for uploads. Deleting documents is not exposed. `npm run dev` and `npm start`
listen on `127.0.0.1` only.

| Variable                                 | Required         | Meaning                                                                                         |
| ---------------------------------------- | ---------------- | ----------------------------------------------------------------------------------------------- |
| `DATABASE_URL`                           | yes              | `postgresql+psycopg2://user:password@host:5432/db`                                              |
| `API_KEY`                                | yes              | shared key for the HTTP API. If unset, every path except `/health` returns 503                  |
| `TEST_DATABASE_URL`                      | for tests        | a separate database, because tests empty its tables                                             |
| `OPENROUTER_API_KEY`, `OPENROUTER_MODEL` | for `/agent/ask` | the agent's chat model, which must support tool calling. Without both, `/agent/ask` returns 503 |
| `GEMINI_API_KEY`, `GEMINI_MODEL`         | no               | set both to use Gemini in `/ask`; otherwise answers are extractive                              |

Free OpenRouter models are rate limited and may log prompts, so use non-private documents
with them. These variables go in `backend/.env`, which Git ignores.

The frontend reads `frontend/.env.local`, which Git also ignores:

- `APP_PASSWORD`: the password for the web page.
- `API_KEY`: the same value as in `backend/.env`.
- `BACKEND_URL`: optional, defaults to `http://127.0.0.1:8000`.

## Access control

This is one shared key and one shared password, not user accounts.

- The API checks `X-API-Key` before it reads the request body. Only `/health` is public.
- The web page uses HTTP Basic auth. The Next.js server adds the API key to forwarded
  requests, so the browser never receives it.
- Writes that a browser marks as coming from another site are refused.
- Basic auth sends the password with every request, so anything beyond localhost needs HTTPS.

Generate a key with `python -c "import secrets; print(secrets.token_urlsafe(32))"`.

## API

| Method | Path                  | Purpose                                                                                                                                                                                         |
| ------ | --------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| POST   | `/documents`          | upload a file (415 unsupported type, 422 unreadable, 413 too large)                                                                                                                             |
| GET    | `/documents`          | list documents                                                                                                                                                                                  |
| DELETE | `/documents/{id}`     | delete a document and its chunks                                                                                                                                                                |
| POST   | `/ask`                | `{question, top_k}` returns `{answer, grounded, sources[]}`                                                                                                                                     |
| POST   | `/agent/ask`          | same request; returns `{answer, grounded, citations_ok, sources[]}` where each source is a `document` or a `web` page. 503 if the model is busy or not configured, 502 for other model failures |
| GET    | `/sources/{chunk_id}` | full text of a cited chunk                                                                                                                                                                      |
| GET    | `/health`             | liveness check                                                                                                                                                                                  |

## Tests

```powershell
cd backend
python -m pip install -r requirements-dev.txt
python -m pytest -v
ruff check .
```

Tests use a deterministic fake embedder and scripted fake chat models, so they are fast and
need no model download or API key. Database tests need `TEST_DATABASE_URL`. CI runs the
backend tests against a pgvector Postgres container and lints and builds the frontend.

## Known limitations

- No user accounts, and no limit on password or key guesses.
- The agent has been tried by hand on a few questions, not evaluated. The numbers below are for
  retrieval only, so no accuracy figure exists for agent answers yet.
- Retrieval evaluation: 64 questions (51 answerable, 13 unanswerable) over six English and
  Arabic documents (hit@1 0.78, hit@3 0.88; Arabic 0.65 / 0.80, English 0.87 / 0.94; see
  `evaluation/results/baseline_retrieval_64q.txt`). The six newest questions deliberately
  share no Latin terms with the passage that answers them, and four of the six were not in
  the top five, so cross-language retrieval is the weak spot. Top scores for answerable and
  unanswerable questions overlap, so no similarity cutoff separates them; refusals have to
  come from the model and will be measured at answer level.
- Retrieval always returns `top_k` chunks, relevant or not. The model usually ignores the
  extra ones, and the `cited` flag shows which sources the answer used.
- No masking of personal data in documents sent to the model.
- Ingestion is synchronous; background jobs are planned.
- Scanned PDFs are not supported (no OCR). Arabic text extraction from PDFs can come out garbled.
- The Gemini integration has not been verified against the live API.
- A caller with a valid key can send an oversized upload that is received in full before the
  10 MB check runs; use a proxy limit in production.
- The web page has no history or streaming yet.
