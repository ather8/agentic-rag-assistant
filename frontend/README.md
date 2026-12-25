# Frontend

Next.js 16 and React 19 web page for the [Agentic RAG Assistant](../README.md).

## Features

- Overview of the document library.
- Ask a question, open clickable `[n]` citations and full source passages, copy the answer.
- Query history: search, pages of 20, reopen, delete, export to CSV.
- Document library: upload (`.txt`, `.md`, `.pdf`, up to 10 MB), search, filter, sort, delete.

## Run

Start the backend first (see the main README). Needs Node 20.9+.

Create `frontend/.env.local` with `APP_PASSWORD` and `API_KEY` (the same key as the backend).
`BACKEND_URL` is optional and defaults to `http://127.0.0.1:8000`. Then:

```powershell
cd frontend
npm install
npm run dev
```

Open http://127.0.0.1:3000 and sign in with any user name and your `APP_PASSWORD`.

## Check

```powershell
npm run lint
npx tsc --noEmit
npm run build
```

## Layout

- `src/app/page.tsx` and `page.module.css`: the page.
- `src/proxy.ts`: password check; adds the API key on the server for `/api/` requests.
- `next.config.ts`: the backend routes the page can reach.
