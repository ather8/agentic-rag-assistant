# Agentic RAG Assistant

[![CI](https://github.com/ather8/agentic-rag-assistant/actions/workflows/ci.yml/badge.svg)](https://github.com/ather8/agentic-rag-assistant/actions/workflows/ci.yml)

Upload documents (`.txt`, `.md`, `.pdf`), ask questions, and get answers with numbered
citations that point back to the exact passage and page. English and Arabic questions are
supported, including an Arabic question about an English document.

**Live demo:** https://agentic-rag-assistant-one.vercel.app/ (click "Try the read-only demo"; no password needed)

**Status:** Backend, tool-using agent, MCP server and web page work, behind a shared API key and
page passwords. The web app and API are hosted on Vercel with Neon Postgres; the MCP server runs
locally. Answers have been [evaluated](#evaluation). The free agent model has a daily request
limit, so the demo can be unavailable for a while.

## Demo

https://github.com/user-attachments/assets/07872e49-c578-4c79-8704-259de3e6b796

## Screenshots

**Ask:** an answer with a numbered citation.

![Ask page with a cited answer](docs/screenshots/ask.png)

**Library:** the indexed documents and upload panel.

![Library page listing sample documents](docs/screenshots/library.png)

**History:** saved questions, with search and CSV export.

![History page with a saved question](docs/screenshots/history.png)

## Architecture

```mermaid
flowchart LR
    B[Browser] -->|password| N["Next.js<br/>pages and proxy"]
    N -->|API key| A[FastAPI]
    A -->|upload| I["Parse, chunk, embed<br/>(e5-small)"]
    I --> D[("Postgres + pgvector<br/>documents, chunks, history")]
    A -->|/agent/ask| G[LangGraph agent]
    G -->|search_documents| D
    G -->|fetch_page| W[Web page from the question]
    G <--> L[OpenRouter model]
    A -->|library, history, sources| D
    C[MCP client] -->|stdio| M["MCP server<br/>read-only"]
    M --> D
```

The web page asks questions through the agent. The MCP server is a separate way into the same
documents; the agent does not use it. The `/ask` baseline is left out of the diagram.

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
python -m pip install -r backend\requirements.txt
copy backend\.env.example backend\.env      # then edit it and set API_KEY
cd backend
python -m uvicorn app.main:app --reload --no-proxy-headers
```

Check it with http://127.0.0.1:8000/health. Every other path, including `/docs`, needs the
`X-API-Key` header (see [Access control](#access-control)). The first upload downloads the
embedding model (about 135 MB), a quantized ONNX copy of multilingual-e5-small.

**Frontend** (second terminal, backend running):

```powershell
cd frontend
npm install
notepad .env.local      # set APP_PASSWORD and API_KEY
npm run dev
```

Open http://127.0.0.1:3000 and sign in with your `APP_PASSWORD`. The web app
has three pages:

- **Ask** (`/`): ask a question, open cited passages and copy the answer.
- **Library** (`/library`): upload `.txt`, `.md` or `.pdf` files up to 4 MB, search, filter and
  delete them.
- **History** (`/history`): search, reopen, delete and export saved questions and answers.

Next.js forwards only the routes these pages need to the backend (`BACKEND_URL`, default
`http://127.0.0.1:8000`); they are listed in `frontend/next.config.ts`.
More in [frontend/README.md](frontend/README.md). `npm run dev` and `npm start` listen on
`127.0.0.1` only.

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
- `DEMO_PASSWORD`: optional read-only password. It must differ from `APP_PASSWORD`. Setting it
  also shows a "Try the read-only demo" button that signs anyone in without typing it.
- `API_KEY`: the same value as in `backend/.env`.
- `BACKEND_URL`: optional, defaults to `http://127.0.0.1:8000`.

## Access control

This is one shared key and two shared passwords, not user accounts. `APP_PASSWORD` can read,
upload and delete. `DEMO_PASSWORD` can read documents and history and ask questions, but
cannot upload or delete. Its questions are saved to the shared history.

- The API checks `X-API-Key` before it reads the request body. Only `/health` is public.
- The web page has a login page. A signed, HttpOnly cookie keeps you signed in for 8 hours;
  signing out clears it in that browser only. The Next.js server adds the API key to
  forwarded requests, so the browser never receives it.
- Writes that a browser marks as coming from another site are refused.
- The password and session cookie travel with requests, so anything beyond localhost needs HTTPS.
- After 10 wrong API keys in 5 minutes from one address, the API returns `429` for 5 minutes,
  even for the right key. Keep `--no-proxy-headers` on uvicorn: without it, a local caller can
  choose its own address with an `X-Forwarded-For` header.
- After 10 wrong passwords in 5 minutes, the web page does the same. This is one counter for
  everyone, stored in the database, so anyone's wrong guesses lock all users out. Each server
  instance may rely on a "not locked" answer for up to 5 seconds.

Generate a key with `python -c "import secrets; print(secrets.token_urlsafe(32))"`.

## Security (OWASP review)

A short self-review against common OWASP risks. It is not a penetration test.

**Protected**

- **Access:** every API route except `/health` needs the key; cross-site writes are refused.
- **Password and key guessing:** temporary lockout (above).
- **Injection:** database queries go through SQLAlchemy with bound parameters. CSV export
  neutralises spreadsheet formulas.
- **Server-side request forgery:** `fetch_page` is limited as described under safety rules.
- **Prompt injection:** reduced by wrapping passages as untrusted data, not eliminated.
- **Large uploads:** the API stops receiving a body shortly after the 4 MB limit.

**Not protected**

- No user accounts or audit log. Anyone with `APP_PASSWORD` can delete everything.
- No HTTPS of its own.
- No rate limit on valid requests, so a signed-in user can use up the model quota.
- No masking of personal data sent to the model.
- No automated dependency scanning.
- The API key lockout counter is in memory: a restart clears it, and separate instances do not
  share it. A long random key is what protects the API.

## API

| Method | Path                  | Purpose                                                                                                                                                                                         |
| ------ | --------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| POST   | `/documents`          | upload a file (415 unsupported type, 422 unreadable, 413 too large)                                                                                                                             |
| GET    | `/documents`          | list documents                                                                                                                                                                                  |
| DELETE | `/documents/{id}`     | delete a document and its chunks                                                                                                                                                                |
| POST   | `/ask`                | `{question, top_k}` returns `{answer, grounded, sources[]}`                                                                                                                                     |
| POST   | `/agent/ask`          | same request; returns `{answer, grounded, citations_ok, sources[]}` where each source is a `document` or a `web` page. 503 if the model is busy or not configured, 502 for other model failures |
| GET    | `/sources/{chunk_id}` | full text of a cited chunk                                                                                                                                                                      |
| GET    | `/history`            | saved questions, newest first; `limit`, `offset`, search `q`                                                                                                                                    |
| GET    | `/history/export`     | matching history as CSV; search `q`                                                                                                                                                             |
| GET    | `/history/{id}`       | one saved answer with its sources                                                                                                                                                               |
| DELETE | `/history/{id}`       | delete a saved answer                                                                                                                                                                           |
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
backend tests against a pgvector Postgres container and lints, tests and builds the frontend.

## Evaluation

64 questions (51 answerable, 13 unanswerable) over six English and Arabic documents. The agent
ran on `nvidia/nemotron-3.5-lightning:free`. The baseline is `/ask` in extractive mode, which
quotes the top passages without a language model.

| Measure                          | `/ask` baseline, automatic | Agent, automatic | Agent, hand-checked |
| -------------------------------- | -------------------------- | ---------------- | ------------------- |
| Answerable, correct              | 25/51                      | 34/51            | 41/51               |
| Unanswerable, correctly refused  | 0/13                       | 12/13            | 13/13               |
| Expected source among citations  | 45/51                      | 40/51            | not checked         |

How to read these figures:

- Only answers flagged by the automatic scorer were checked by hand. Passed answers were not,
  and neither was the baseline, so compare the baseline with the agent's automatic column.
- For the baseline, "correct" only means the expected facts appear in the quoted text.
- The baseline cites every passage it quotes, so its source figure is not a like-for-like
  comparison with the agent, which chooses what to cite.
- The agent's answers were generated once and cached. Its source figure comes from those same
  answers rescored after a citation parser fix (39/51 before). On the same basis, citations
  were valid for 42/51 answerable questions (41/51 before).
- A later prompt change keeps the refusal sentence in English. The figures above do not use it.

Details are in `backend/evaluation/results/`.

Retrieval alone, on the same questions: hit@1 0.78, hit@3 0.88 (Arabic 0.65 / 0.80, English
0.87 / 0.94).

## Known limitations

- No user accounts. See [Security](#security-owasp-review).
- Cross-language retrieval is a weak spot: four of six questions that share no Latin terms
  with the passage that answers them did not find it in the top five.
- Top retrieval scores for answerable and unanswerable questions overlap, so no similarity
  cutoff separates them. Refusals have to come from the model.
- Retrieval always returns `top_k` chunks, relevant or not. The model usually ignores the
  extra ones, and the `cited` flag shows which sources the answer used.
- No masking of personal data in documents sent to the model.
- Ingestion is synchronous; background jobs are planned.
- Scanned PDFs are not supported (no OCR). Arabic text extraction from PDFs can come out garbled.
- The Gemini integration has not been verified against the live API.
- Questions and answers from the agent are saved in the database until you delete them.
- The web page does not stream answers yet.
