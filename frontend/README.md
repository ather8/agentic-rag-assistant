# Agentic RAG Assistant — Update 02

## Full source passage inspection

Extract this ZIP directly into your existing `frontend` folder, preserving the included `src/app/` paths and allowing the changed files to be overwritten.

### Included changes

- Adds the authenticated Next.js rewrite `/api/sources/:chunkId` to the existing FastAPI `GET /sources/{chunk_id}` endpoint.
- Adds an **Inspect full passage** action to document-source cards returned with an AI answer.
- Fetches the full passage only when requested (no eager loading of all source text).
- Displays filename, document ID, chunk index, page number when available, and the complete passage.
- Adds loading, error, and close states.
- Keeps the existing question and answer visible while the passage is inspected.
- Web sources are not offered the document-chunk inspection action.

## Files included

- `src/app/page.tsx`
- `src/app/page.module.css`
- `next.config.ts`

No backend files, database schema, authentication logic, or RAG pipeline are changed.

## Git commands

Run these from the repository root (`D:\Projects\agentic-rag-assistant`):

```powershell
git status
git add frontend/
git commit -m "feat: add full source passage inspection"
git push origin main
```

## Validation

The source endpoint and response fields were checked against the supplied FastAPI code and its existing tests. A local frontend build/lint could not be completed in the packaging environment because dependencies were not installed and `npm ci` timed out. After extracting, run the following from `frontend`:

```powershell
npm run lint
npx tsc --noEmit
npm run build
```

Then test by asking a question that returns at least one document source and selecting **Inspect full passage**. Confirm the complete passage and its metadata appear, then close the panel and verify the answer remains visible.
