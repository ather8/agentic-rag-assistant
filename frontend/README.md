# Frontend

Next.js 16 and React 19 web page for the [Agentic RAG Assistant](../README.md).

## Features

- **Ask** (`/`): ask a question, open clickable `[n]` citations and full source passages, copy
  the answer.
- **Library** (`/library`): overview, upload (`.txt`, `.md`, `.pdf`, up to 10 MB), search,
  filter, sort and delete.
- **History** (`/history`): search, pages of 20, reopen, delete and export to CSV.

A question in progress and the current answer are kept when you switch pages. A full browser
reload clears them.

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
npm test
npx tsc --noEmit
npm run build
```

## Layout

- `src/app/page.tsx`, `library/page.tsx`, `history/page.tsx`: the three pages.
- `src/app/components/`: panels, navigation and `Workspace.tsx`, which holds the shared state.
- `src/app/lib.ts`: API calls, types and citation parsing.
- `src/app/page.module.css`: styles.
- `src/proxy.ts`: password check and lockout (`lockout.ts`); adds the API key on the server for `/api/` requests.
- `next.config.ts`: the backend routes the page can reach.
