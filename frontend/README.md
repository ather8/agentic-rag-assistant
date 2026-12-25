# Agentic RAG Assistant — Update 01

This incremental update adds the first approved functional improvements and the dark, fixed-sidebar application shell.

## Included
- Live document library backed by `GET /documents`.
- Document filename, indexed passage count, and upload date.
- Manual refresh and automatic refresh after a successful upload.
- Document deletion with a browser confirmation, backed by `DELETE /documents/{document_id}`.
- Upload feedback and refreshed document totals.
- Dark enterprise styling inspired by the supplied UAE Command Center reference.
- Responsive layout for narrower screens.

## Apply
1. Unzip this archive into the root of your existing **frontend** project, preserving the folder structure and allowing files to be replaced.
2. Keep your existing `.env.local`, `src/proxy.ts`, backend, and all other files unchanged.
3. Restart the Next.js development server.

No backend changes are included. The existing backend already exposes the document list and delete endpoints. The Next.js rewrite for the document-specific delete route is added here; the existing authentication proxy remains unchanged and continues to protect `/api/*` requests.

## Validate
From the frontend project directory:

```bash
npm run lint
npx tsc --noEmit
npm run build
```

Then verify that the library loads, refresh works, upload adds a document to the list, and deletion removes it after confirmation.

## Git commands
Review the changes first, then commit directly to `main`:

```bash
git status
git add src/app/page.tsx src/app/page.module.css src/app/globals.css next.config.ts
git commit -m "feat: add document library and dark workspace"
git push origin main
```

Do not use `git add .` if you have unrelated local changes; stage only the listed files.
