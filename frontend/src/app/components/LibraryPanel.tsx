import { useMemo, useState } from "react";
import styles from "../page.module.css";
import { useReadOnly } from "./role";
import { formatDate, type UploadedDocument } from "../lib";

type Props = {
  documents: UploadedDocument[];
  documentsLoading: boolean;
  documentsError: string | null;
  deleteError: string | null;
  deletingId: number | null;
  removeDocument: (document: UploadedDocument) => Promise<void>;
};

export function LibraryPanel({ documents, documentsLoading, documentsError, deleteError, deletingId, removeDocument }: Props) {
  const readOnly = useReadOnly();
  const [documentSearch, setDocumentSearch] = useState("");
  const [documentType, setDocumentType] = useState<"all" | "pdf" | "txt" | "md">("all");
  const [documentSort, setDocumentSort] = useState<"newest" | "oldest" | "name" | "passages">("newest");

  const visibleDocuments = useMemo(() => {
    const normalizedSearch = documentSearch.trim().toLocaleLowerCase();
    const filtered = documents.filter((document) => {
      const extension = document.filename.toLowerCase().split(".").pop() ?? "";
      const matchesType = documentType === "all" || extension === documentType;
      const matchesSearch = !normalizedSearch || document.filename.toLocaleLowerCase().includes(normalizedSearch);
      return matchesType && matchesSearch;
    });

    return filtered.sort((a, b) => {
      if (documentSort === "name") return a.filename.localeCompare(b.filename);
      if (documentSort === "passages") return b.n_chunks - a.n_chunks || a.filename.localeCompare(b.filename);
      const aTime = new Date(a.created_at).getTime();
      const bTime = new Date(b.created_at).getTime();
      const dateOrder = (Number.isNaN(aTime) ? 0 : aTime) - (Number.isNaN(bTime) ? 0 : bTime);
      return documentSort === "newest" ? -dateOrder : dateOrder;
    });
  }, [documents, documentSearch, documentSort, documentType]);

  return (
              <section className={styles.panel} id="documents">
                <div className={styles.panelHeading}><div><p className={styles.eyebrow}>KNOWLEDGE BASE</p><h2>Document library</h2><p>Manage the files available to your AI assistant.</p></div>{!documentsLoading && !(documentsError && documents.length === 0) && <span className={styles.panelTag}>{documents.length} FILES</span>}</div>
                {documentsError && <p className={styles.error} role="alert">{documentsError}</p>}
                {deleteError && <p className={styles.error} role="alert">{deleteError}</p>}
                {!documentsLoading && documents.length > 0 && <div className={styles.libraryTools}>
                  <label className={styles.librarySearchLabel} htmlFor="document-search">Find a document</label>
                  <input id="document-search" className={styles.librarySearch} type="search" value={documentSearch} onChange={(event) => setDocumentSearch(event.target.value)} placeholder="Search filenames…" />
                  <div className={styles.librarySelects}>
                    <label>Format <select className={styles.librarySelect} value={documentType} onChange={(event) => setDocumentType(event.target.value as typeof documentType)}><option value="all">All formats</option><option value="pdf">PDF</option><option value="txt">TXT</option><option value="md">Markdown</option></select></label>
                    <label>Sort by <select className={styles.librarySelect} value={documentSort} onChange={(event) => setDocumentSort(event.target.value as typeof documentSort)}><option value="newest">Newest first</option><option value="oldest">Oldest first</option><option value="name">Name (A–Z)</option><option value="passages">Most passages</option></select></label>
                  </div>
                  <p className={styles.libraryResultCount} role="status">Showing {visibleDocuments.length} of {documents.length} documents</p>
                </div>}
                {documentsLoading ? <div className={styles.emptyState}>Loading your document library…</div> : documents.length === 0 ? documentsError ? null : <div className={styles.emptyState}><span className={styles.emptyIcon}>▤</span><strong>No documents yet</strong><p>Upload a PDF, TXT or Markdown file to give your assistant a knowledge base.</p></div> : visibleDocuments.length === 0 ? <div className={styles.emptyState}><strong>No matching documents</strong><p>Try another filename or format filter.</p><button type="button" className={styles.clearFiltersButton} onClick={() => { setDocumentSearch(""); setDocumentType("all"); }}>Clear filters</button></div> : <div className={styles.documentList}>{visibleDocuments.map((document) => <article className={styles.documentRow} key={document.id}><div className={styles.fileIcon}>{document.filename.toLowerCase().endsWith(".pdf") ? "PDF" : document.filename.toLowerCase().endsWith(".md") ? "MD" : "TXT"}</div><div className={styles.documentInfo}><strong title={document.filename}>{document.filename}</strong><span>{document.n_chunks} indexed passages · Added {formatDate(document.created_at)}</span></div><span className={styles.indexedStatus}><span className={styles.statusDot} /> INDEXED</span>{!readOnly && <button className={styles.deleteButton} onClick={() => void removeDocument(document)} disabled={deletingId !== null} aria-label={`Delete ${document.filename}`} title="Delete document">{deletingId === document.id ? "…" : "×"}</button>}</article>)}</div>}
              </section>
  );
}
