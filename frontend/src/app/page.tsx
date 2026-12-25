"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import styles from "./page.module.css";

type Source = {
  n: number;
  kind: "document" | "web";
  title: string;
  chunk_id: number | null;
  page: number | null;
  snippet: string;
  cited: boolean;
};

type AgentAnswer = {
  answer: string;
  grounded: boolean;
  citations_ok: boolean | null;
  sources: Source[];
  saved?: boolean;
};

type FullSource = {
  chunk_id: number;
  document_id: number;
  filename: string;
  page: number | null;
  chunk_index: number;
  content: string;
};

type UploadedDocument = {
  id: number;
  filename: string;
  content_type: string | null;
  n_chunks: number;
  created_at: string;
};

type HistorySummary = {
  id: number;
  question: string;
  grounded: boolean;
  created_at: string;
};

type HistoryDetail = HistorySummary & {
  answer: string;
  citations_ok: boolean | null;
  sources: Source[];
};

const ACCEPTED_EXTENSIONS = [".txt", ".md", ".pdf"];
const MAX_UPLOAD_BYTES = 10 * 1024 * 1024;

async function errorMessage(response: Response, fallback: string) {
  const body = await response.json().catch(() => null);
  return typeof body?.detail === "string" ? body.detail : fallback;
}

async function askAgent(question: string): Promise<AgentAnswer> {
  const response = await fetch("/api/agent/ask", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, top_k: 5 }),
  });
  if (!response.ok) throw new Error(await errorMessage(response, "Request failed."));
  return response.json();
}

async function listDocuments(): Promise<UploadedDocument[]> {
  const response = await fetch("/api/documents", { cache: "no-store" });
  if (!response.ok) throw new Error(await errorMessage(response, "Could not load documents."));
  return response.json();
}

async function uploadDocument(file: File): Promise<UploadedDocument> {
  const form = new FormData();
  form.append("file", file);
  const response = await fetch("/api/documents", { method: "POST", body: form });
  if (!response.ok) throw new Error(await errorMessage(response, "Upload failed."));
  return response.json();
}

async function getFullSource(chunkId: number): Promise<FullSource> {
  const response = await fetch(`/api/sources/${chunkId}`, { cache: "no-store" });
  if (!response.ok) throw new Error(await errorMessage(response, "Could not load the full source passage."));
  return response.json();
}

async function deleteDocument(id: number): Promise<void> {
  const response = await fetch(`/api/documents/${id}`, { method: "DELETE" });
  if (!response.ok) throw new Error(await errorMessage(response, "Please try again."));
}

async function listHistory(search: string, offset: number): Promise<HistorySummary[]> {
  const params = new URLSearchParams({ limit: "20", offset: String(offset) });
  if (search.trim()) params.set("q", search.trim());
  const response = await fetch(`/api/history?${params.toString()}`, { cache: "no-store" });
  if (!response.ok) throw new Error(await errorMessage(response, "Could not load query history."));
  return response.json();
}

async function exportHistory(search: string): Promise<void> {
  const params = new URLSearchParams();
  if (search.trim()) params.set("q", search.trim());
  const response = await fetch(`/api/history/export?${params.toString()}`, { cache: "no-store" });
  if (!response.ok) throw new Error(await errorMessage(response, "Could not export query history."));
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = "agentic-rag-query-history.csv";
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}

async function getHistoryItem(id: number): Promise<HistoryDetail> {
  const response = await fetch(`/api/history/${id}`, { cache: "no-store" });
  if (!response.ok) throw new Error(await errorMessage(response, "Could not open this saved answer."));
  return response.json();
}

async function deleteHistoryItem(id: number): Promise<void> {
  const response = await fetch(`/api/history/${id}`, { method: "DELETE" });
  if (!response.ok) throw new Error(await errorMessage(response, "Could not delete this history item."));
}

function checkFile(file: File): string | null {
  const name = file.name.toLowerCase();
  if (!ACCEPTED_EXTENSIONS.some((extension) => name.endsWith(extension))) {
    return `Unsupported file type. Use ${ACCEPTED_EXTENSIONS.join(", ")}.`;
  }
  if (file.size === 0) return "The file is empty.";
  if (file.size > MAX_UPLOAD_BYTES) return "The file is larger than 10 MB.";
  return null;
}

function formatDate(value: string) {
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? "Date unavailable"
    : new Intl.DateTimeFormat(undefined, { dateStyle: "medium" }).format(date);
}

// Keep these rules in step with cited_numbers() in backend/app/generation.py.
const CITATION_GROUP = /([\[\u3010][\d\u0660-\u0669\u06f0-\u06f9\s,\u060c\-\u2010-\u2015\u2212]+[\]\u3011])/g;
const MAX_RANGE = 20;

// "1-3" -> [1, 2, 3]. Returns [] for anything the backend would not count.
function citationNumbers(part: string): number[] {
  const bounds = part
    .split(/[\-\u2010-\u2015\u2212]/)
    .map((value) => value.trim())
    .filter((value) => /^[\d\u0660-\u0669\u06f0-\u06f9]+$/.test(value))
    // The low four bits of an Arabic-Indic digit are its value.
    .map((value) => Number(value.replace(/[\u0660-\u0669\u06f0-\u06f9]/g, (digit) => String(digit.charCodeAt(0) & 0xf))));
  if (bounds.length === 1) return bounds;
  if (bounds.length !== 2) return [];
  const [start, end] = bounds;
  if (end < start || end - start >= MAX_RANGE) return [];
  return Array.from({ length: end - start + 1 }, (_, offset) => start + offset);
}

export default function Home() {
  const [question, setQuestion] = useState("");
  const [result, setResult] = useState<AgentAnswer | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [documents, setDocuments] = useState<UploadedDocument[]>([]);
  const [documentsLoading, setDocumentsLoading] = useState(true);
  const [documentsError, setDocumentsError] = useState<string | null>(null);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<number | null>(null);
  const [history, setHistory] = useState<HistorySummary[]>([]);
  const [historyLoading, setHistoryLoading] = useState(true);
  const [historySearch, setHistorySearch] = useState("");
  // A new object each time, so asking for the same search or page again still reloads it
  const [historyQuery, setHistoryQuery] = useState({ search: "", offset: 0 });
  const { search: historyAppliedSearch, offset: historyOffset } = historyQuery;
  const [historyHasMore, setHistoryHasMore] = useState(false);
  const [historyError, setHistoryError] = useState<string | null>(null);
  const [historyExporting, setHistoryExporting] = useState(false);
  const [historyDetailLoadingId, setHistoryDetailLoadingId] = useState<number | null>(null);
  const [historyDeleteId, setHistoryDeleteId] = useState<number | null>(null);
  const [activeHistoryId, setActiveHistoryId] = useState<number | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [uploaded, setUploaded] = useState<UploadedDocument | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [fullSource, setFullSource] = useState<FullSource | null>(null);
  const [sourceLoadingId, setSourceLoadingId] = useState<number | null>(null);
  const [sourceError, setSourceError] = useState<string | null>(null);
  const [activeCitation, setActiveCitation] = useState<number | null>(null);
  const [copyFeedback, setCopyFeedback] = useState<string | null>(null);
  const [documentSearch, setDocumentSearch] = useState("");
  const [documentType, setDocumentType] = useState<"all" | "pdf" | "txt" | "md">("all");
  const [documentSort, setDocumentSort] = useState<"newest" | "oldest" | "name" | "passages">("newest");
  const fileInput = useRef<HTMLInputElement>(null);
  const fileProblem = file ? checkFile(file) : null;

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

  const overview = useMemo(() => {
    const formats = documents.reduce((counts, document) => {
      const extension = document.filename.toLowerCase().split(".").pop();
      if (extension === "pdf") counts.pdf += 1;
      else if (extension === "txt") counts.txt += 1;
      else if (extension === "md") counts.md += 1;
      return counts;
    }, { pdf: 0, txt: 0, md: 0 });

    const recent = [...documents].sort((a, b) => {
      const aTime = new Date(a.created_at).getTime();
      const bTime = new Date(b.created_at).getTime();
      return (Number.isNaN(bTime) ? 0 : bTime) - (Number.isNaN(aTime) ? 0 : aTime);
    }).slice(0, 4);

    return {
      totalDocuments: documents.length,
      totalPassages: documents.reduce((sum, document) => sum + document.n_chunks, 0),
      formats,
      recent,
    };
  }, [documents]);

  const refreshDocuments = useCallback(async () => {
    setDocumentsLoading(true);
    setDocumentsError(null);
    setDeleteError(null);
    try {
      setDocuments(await listDocuments());
    } catch (e) {
      setDocumentsError(e instanceof Error ? e.message : "Could not load documents.");
    } finally {
      setDocumentsLoading(false);
    }
  }, []);

  useEffect(() => {
    let isActive = true;

    async function loadInitialDocuments() {
      try {
        const loadedDocuments = await listDocuments();
        if (isActive) setDocuments(loadedDocuments);
      } catch (e) {
        if (isActive) {
          setDocumentsError(e instanceof Error ? e.message : "Could not load documents.");
        }
      } finally {
        if (isActive) setDocumentsLoading(false);
      }
    }

    void loadInitialDocuments();
    return () => {
      isActive = false;
    };
  }, []);

  // Only the latest request may update the list; a slower, older reply is ignored
  useEffect(() => {
    let isActive = true;
    listHistory(historyQuery.search, historyQuery.offset)
      .then((items) => {
        if (!isActive) return;
        setHistory(items);
        setHistoryHasMore(items.length === 20);
      })
      .catch((e) => {
        if (!isActive) return;
        setHistory([]);
        setHistoryHasMore(false);
        setHistoryError(e instanceof Error ? e.message : "Could not load query history.");
      })
      .finally(() => {
        if (isActive) setHistoryLoading(false);
      });
    return () => {
      isActive = false;
    };
  }, [historyQuery]);

  function loadHistory(changes: { search?: string; offset?: number } = {}) {
    setHistoryLoading(true);
    setHistoryError(null);
    setHistoryQuery((current) => ({ ...current, ...changes }));
  }

  async function upload(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file || uploading || fileProblem) return;
    setUploading(true);
    setUploadError(null);
    setUploaded(null);
    try {
      const saved = await uploadDocument(file);
      setUploaded(saved);
      setFile(null);
      if (fileInput.current) fileInput.current.value = "";
      await refreshDocuments();
    } catch (e) {
      setUploadError(e instanceof TypeError ? "Could not reach the server." : e instanceof Error ? e.message : "Upload failed.");
    } finally {
      setUploading(false);
    }
  }

  async function removeDocument(document: UploadedDocument) {
    const confirmed = window.confirm(`Delete “${document.filename}”? Its indexed passages will also be removed.`);
    if (!confirmed || deletingId !== null) return;
    setDeletingId(document.id);
    setDeleteError(null);
    try {
      await deleteDocument(document.id);
      setDocuments((current) => current.filter((item) => item.id !== document.id));
    } catch (e) {
      const reason = e instanceof Error ? e.message : "Please try again.";
      setDeleteError(`Could not delete “${document.filename}”. ${reason}`);
    } finally {
      setDeletingId(null);
    }
  }

  async function handleExportHistory() {
    setHistoryExporting(true);
    setHistoryError(null);
    try {
      await exportHistory(historyAppliedSearch);
    } catch (e) {
      setHistoryError(e instanceof Error ? e.message : "Could not export query history.");
    } finally {
      setHistoryExporting(false);
    }
  }

  async function openHistoryItem(item: HistorySummary) {
    setHistoryDetailLoadingId(item.id);
    setHistoryError(null);
    try {
      const saved = await getHistoryItem(item.id);
      setQuestion(saved.question);
      setResult({ answer: saved.answer, grounded: saved.grounded, citations_ok: saved.citations_ok, sources: saved.sources });
      setActiveHistoryId(saved.id);
      setError(null);
      setFullSource(null);
      setSourceError(null);
      setActiveCitation(null);
      setCopyFeedback(null);
      document.getElementById("ask")?.scrollIntoView({ behavior: "smooth", block: "start" });
    } catch (e) {
      setHistoryError(e instanceof Error ? e.message : "Could not open this saved answer.");
    } finally {
      setHistoryDetailLoadingId(null);
    }
  }

  async function removeHistoryItem(item: HistorySummary) {
    const confirmed = window.confirm("Delete this saved question and answer from query history?");
    if (!confirmed || historyDeleteId !== null) return;
    setHistoryDeleteId(item.id);
    setHistoryError(null);
    try {
      await deleteHistoryItem(item.id);
      if (activeHistoryId === item.id) setActiveHistoryId(null);
      loadHistory(history.length === 1 && historyOffset >= 20 ? { offset: historyOffset - 20 } : {});
    } catch (e) {
      setHistoryError(e instanceof Error ? e.message : "Could not delete this history item.");
    } finally {
      setHistoryDeleteId(null);
    }
  }

  async function inspectSource(source: Source) {
    if (source.kind !== "document" || source.chunk_id === null) return;
    setActiveCitation(source.n);
    setSourceLoadingId(source.chunk_id);
    setSourceError(null);
    setFullSource(null);
    try {
      setFullSource(await getFullSource(source.chunk_id));
    } catch (e) {
      setSourceError(e instanceof Error ? e.message : "Could not load the full source passage.");
    } finally {
      setSourceLoadingId(null);
    }
  }

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!question.trim() || loading) return;
    setLoading(true);
    setError(null);
    setResult(null);
    setFullSource(null);
    setSourceError(null);
    setActiveCitation(null);
    setCopyFeedback(null);
    setActiveHistoryId(null);
    try {
      setResult(await askAgent(question));
      loadHistory({ offset: 0 });
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong.");
    } finally {
      setLoading(false);
    }
  }

  async function copyAnswer(includeSources: boolean) {
    if (!result) return;

    const citedSources = result.sources.filter((source) => source.cited);
    let textToCopy = result.answer;

    if (includeSources) {
      const references = citedSources.map((source) => {
        const location = source.page !== null ? ` · page ${source.page}` : "";
        const kind = source.kind === "web" ? "Web" : "Document";
        return `[${source.n}] ${kind}: ${source.title}${location}${source.snippet ? `\n${source.snippet}` : ""}`;
      });
      textToCopy += `\n\nSources\n${references.length ? references.join("\n\n") : "No sources were marked as cited."}`;
    }

    try {
      await navigator.clipboard.writeText(textToCopy);
      setCopyFeedback(includeSources ? "Answer and cited sources copied." : "Answer copied.");
    } catch {
      setCopyFeedback("Clipboard access is unavailable in this browser.");
    }
  }

  function renderCitation(number: number, key: string) {
    const label = `[${number}]`;
    const source = result?.sources.find((item) => item.n === number);
    if (!source) return <span key={key}>{label}</span>;
    if (source.kind === "web") {
      let safeUrl: string | null = null;
      try {
        const parsed = new URL(source.title);
        if (parsed.protocol === "https:" || parsed.protocol === "http:") safeUrl = parsed.href;
      } catch { /* Keep malformed or non-web source labels non-clickable. */ }
      return safeUrl ? (
        <a key={key} className={`${styles.citation} ${activeCitation === number ? styles.activeCitation : ""}`}
          href={safeUrl} target="_blank" rel="noopener noreferrer" aria-label={`Open web source ${number}`}>
          {label} ↗
        </a>
      ) : <span key={key}>{label}</span>;
    }
    return (
      <button key={key} type="button"
        className={`${styles.citation} ${activeCitation === number ? styles.activeCitation : ""}`}
        onClick={() => void inspectSource(source)} disabled={sourceLoadingId !== null}
        aria-label={`Inspect document source ${number}`} aria-pressed={activeCitation === number}>
        {label}
      </button>
    );
  }

  function renderAnswer(answer: string) {
    // Citation numbers are resolved by the backend-provided `n`, never by array position.
    // With a capturing group, split() puts the bracketed groups at the odd indexes.
    return answer.split(CITATION_GROUP).map((part, index) => {
      const text = <span key={`text-${index}`}>{part}</span>;
      if (index % 2 === 0) return text;
      const numbers = [...new Set(part.slice(1, -1).split(/[,\u060c]/).flatMap(citationNumbers))];
      // A bracket that points to no returned source stays exactly as the model wrote it.
      if (!numbers.some((number) => result?.sources.some((item) => item.n === number))) return text;
      return numbers.flatMap((number, position) => [position ? " " : "", renderCitation(number, `citation-${index}-${number}`)]);
    });
  }

  return (
    <div className={styles.appShell}>
      <aside className={styles.sidebar}>
        <div className={styles.brand}>
          <div className={styles.brandMark}>✳</div>
          <div><strong>KNOWLEDGE STUDIO</strong><span>YOUR PRIVATE LIBRARY</span></div>
        </div>
        <div className={styles.workspaceBadge}><span className={styles.avatar}>AI</span><div><strong>Research workspace</strong><span>Private knowledge base</span></div></div>
        <p className={styles.navLabel}>WORKSPACE</p>
        <nav className={styles.navigation} aria-label="Workspace navigation">
          <a className={styles.navActive} href="#overview"><span>◫</span> Overview</a>
          <a href="#ask"><span>⌕</span> Ask AI</a>
          <a href="#documents"><span>▤</span> Document Library</a>
          <a href="#history"><span>◷</span> Query History</a>
        </nav>
        <p className={styles.navLabel}>SYSTEM</p>
        <div className={styles.systemStatus}><span className={styles.statusDot} /><div><strong>Workspace secured</strong><span>Authenticated session</span></div></div>
        <div className={styles.sidebarFooter}><span className={styles.avatar}>U</span><div><strong>Workspace user</strong><span>Private access</span></div></div>
      </aside>

      <main className={styles.main}>
        <header className={styles.topbar}><div className={styles.breadcrumb}>WORKSPACE <span>›</span> <strong>Overview</strong></div><div className={styles.topStatus}><span className={styles.statusDot} /> AUTHENTICATED</div></header>
        <div className={styles.content}>
          <div className={styles.pageHeading}>
            <div><p className={styles.eyebrow}>DOCUMENT INTELLIGENCE / OVERVIEW</p><h1>Your knowledge workspace</h1><p className={styles.subtitle}>A live view of your indexed library, with direct access to research and source inspection.</p></div>
            <button className={styles.secondaryButton} onClick={() => void refreshDocuments()} disabled={documentsLoading}>↻ <span>{documentsLoading ? "Refreshing…" : "Refresh data"}</span></button>
          </div>

          <section className={styles.metrics} aria-label="Workspace summary">
            <article className={styles.metricCard}><span className={styles.metricIcon}>▤</span><p>Indexed documents</p><strong>{documentsLoading || documentsError ? "—" : documents.length}</strong><span>Available to the assistant</span></article>
            <article className={styles.metricCard}><span className={styles.metricIcon}>⌗</span><p>Indexed passages</p><strong>{documentsLoading || documentsError ? "—" : documents.reduce((sum, item) => sum + item.n_chunks, 0)}</strong><span>Across your document library</span></article>
            <article className={styles.metricCard}><span className={styles.metricIcon}>◈</span><p>Supported formats</p><strong>3</strong><span>PDF · TXT · Markdown</span></article>
          </section>

          <section className={`${styles.panel} ${styles.overviewPanel}`} id="overview" aria-labelledby="overview-title">
            <div className={styles.panelHeading}>
              <div><p className={styles.eyebrow}>WORKSPACE SNAPSHOT</p><h2 id="overview-title">Your library at a glance</h2><p>These figures come directly from the document library endpoint.</p></div>
              <span className={styles.panelTag}>LIVE LIBRARY DATA</span>
            </div>
            {documentsError ? <p className={styles.overviewNotice} role="status">Library details are unavailable until the document service responds. Use Refresh data to try again.</p> : documentsLoading ? <p className={styles.overviewNotice} role="status">Loading library summary…</p> : <div className={styles.overviewGrid}>
              <div className={styles.overviewFormats}>
                <div className={styles.overviewSubheading}><strong>File formats</strong><span>{overview.totalDocuments} total</span></div>
                {([['PDF', overview.formats.pdf], ['TXT', overview.formats.txt], ['Markdown', overview.formats.md]] as const).map(([label, count]) => {
                  const share = overview.totalDocuments ? (count / overview.totalDocuments) * 100 : 0;
                  return <div className={styles.formatRow} key={label}><div><span>{label}</span><strong>{count}</strong></div><div className={styles.formatTrack} aria-label={`${label}: ${count} documents`}><span style={{ width: `${share}%` }} /></div></div>;
                })}
                <p className={styles.overviewFootnote}>Counts reflect file extensions in the indexed document list.</p>
              </div>
              <div className={styles.recentDocuments}>
                <div className={styles.overviewSubheading}><strong>Recently added</strong><a href="#documents">View library →</a></div>
                {overview.recent.length ? <ul className={styles.recentList}>{overview.recent.map((document) => <li key={document.id}><span className={styles.recentFileIcon}>{document.filename.toLowerCase().endsWith('.pdf') ? 'PDF' : document.filename.toLowerCase().endsWith('.md') ? 'MD' : 'TXT'}</span><div><strong title={document.filename}>{document.filename}</strong><span>{document.n_chunks} passages · {formatDate(document.created_at)}</span></div></li>)}</ul> : <div className={styles.overviewEmpty}><strong>Your library is ready for its first document.</strong><span>Upload a PDF, TXT or Markdown file to begin.</span></div>}
              </div>
            </div>}
            <div className={styles.overviewActions}><a href="#ask" className={styles.overviewPrimaryLink}>Ask a question <span>→</span></a><a href="#documents" className={styles.overviewSecondaryLink}>Manage documents</a></div>
          </section>

          <div className={styles.workspaceGrid}>
            <div className={styles.primaryColumn}>
              <section className={styles.panel} id="ask">
                <div className={styles.panelHeading}><div><p className={styles.eyebrow}>AI ASSISTANT</p><h2>Ask a question</h2><p>Answers are generated using the documents currently indexed in your workspace.</p></div><span className={styles.panelTag}>RAG ENABLED</span></div>
                <form className={styles.questionForm} onSubmit={submit}>
                  <label htmlFor="question">Your question</label>
                  <textarea id="question" className={styles.input} dir="auto" value={question} onChange={(e) => setQuestion(e.target.value)} placeholder="Ask something about your uploaded documents…" maxLength={2000} />
                  <div className={styles.formFooter}><span>Up to 2,000 characters</span><button className={styles.primaryButton} aria-busy={loading} disabled={loading || !question.trim()}>{loading ? "Thinking…" : "Ask AI  →"}</button></div>
                </form>
                {error && <p className={styles.error} role="alert">{error}</p>}
                {loading && <div className={styles.loadingState} role="status"><span className={styles.spinner} /> Searching documents and preparing an answer…</div>}
                {result && <div className={styles.answerBlock}>
                  <div className={styles.answerTitle}>
                    <h3>Answer</h3>
                    <div className={styles.answerTools}>
                      <span className={result.grounded ? styles.grounded : styles.ungrounded}>{result.grounded ? "DOCUMENT-GROUNDED" : "NOT GROUNDED"}</span>
                      <button className={styles.answerAction} type="button" onClick={() => void copyAnswer(false)}>Copy answer</button>
                      <button className={styles.answerAction} type="button" onClick={() => void copyAnswer(true)}>Copy with sources</button>
                    </div>
                  </div>
                  {copyFeedback && <p className={styles.copyFeedback} role="status">{copyFeedback}</p>}
                  {result.saved === false && <p className={styles.warning} role="status">This answer could not be saved to query history. Copy it if you need to keep it.</p>}
                  <div className={styles.answer} dir="auto">{renderAnswer(result.answer)}</div>
                  {result.grounded && result.citations_ok === false && <p className={styles.warning}>Some citations do not match the returned sources. Review them before relying on this answer.</p>}
                  {result.sources.length > 0 && <><h3 className={styles.sourcesHeading}>{result.grounded ? "Retrieved sources" : "Passages searched (none used)"}</h3><ul className={styles.sources}>{result.sources.map((source) => <li key={source.n} className={`${styles.source} ${source.cited ? styles.cited : ""} ${activeCitation === source.n ? styles.activeSource : ""}`}><strong>[{source.n}] {source.title}{source.page !== null && ` · page ${source.page}`}</strong><span className={styles.sourceMeta}>{source.cited ? "CITED" : "RETRIEVED"}{source.kind === "web" ? " · WEB" : " · DOCUMENT"}</span><p>{source.snippet}</p>{source.kind === "document" && source.chunk_id !== null && <button className={styles.inspectButton} type="button" onClick={() => void inspectSource(source)} disabled={sourceLoadingId !== null}>{sourceLoadingId === source.chunk_id ? "Loading passage…" : "Inspect full passage →"}</button>}</li>)}</ul>
                  {sourceError && <p className={styles.error} role="alert">{sourceError}</p>}
                  {fullSource && <section className={styles.sourceDetail} aria-live="polite" aria-label="Full source passage">
                    <div className={styles.sourceDetailHeader}><div><p className={styles.eyebrow}>SOURCE INSPECTION</p><h4>{fullSource.filename}</h4><p>Document #{fullSource.document_id} · Chunk {fullSource.chunk_index}{fullSource.page !== null ? ` · Page ${fullSource.page}` : " · Page not available"}</p></div><button className={styles.closeSourceButton} type="button" onClick={() => { setFullSource(null); setActiveCitation(null); }} aria-label="Close source passage">×</button></div>
                    <pre className={styles.fullPassage} dir="auto">{fullSource.content}</pre>
                  </section>}
                  </>}
                </div>}
              </section>

              <section className={styles.panel} id="history">
                <div className={styles.panelHeading}>
                  <div><p className={styles.eyebrow}>SAVED RESEARCH</p><h2>Query history</h2><p>Reopen a previous answer with its original source references.</p></div>
                  <div className={styles.historyHeadingActions}><span className={styles.panelTag}>20 PER PAGE</span><button className={styles.historyRefresh} type="button" onClick={() => void handleExportHistory()} disabled={historyExporting}>{historyExporting ? "Exporting…" : "Export CSV"}</button><button className={styles.historyRefresh} type="button" onClick={() => loadHistory()} disabled={historyLoading}>{historyLoading ? "Loading…" : "Refresh"}</button></div>
                </div>
                <p className={styles.historyPrivacyNote}>Saved in this authenticated workspace. Anyone with workspace access can view its history.</p>
                <form className={styles.historySearchForm} onSubmit={(event) => { event.preventDefault(); loadHistory({ search: historySearch.trim(), offset: 0 }); }}>
                  <label className={styles.historySearchLabel} htmlFor="history-search">Search saved questions and answers</label>
                  <div className={styles.historySearchControls}><input id="history-search" className={styles.historySearchInput} type="search" value={historySearch} onChange={(event) => setHistorySearch(event.target.value)} placeholder="Find a phrase or topic…" maxLength={200} /><button className={styles.historySearchButton} type="submit" disabled={historyLoading}>Search</button>{(historySearch || historyAppliedSearch) && <button className={styles.historyClearButton} type="button" onClick={() => { setHistorySearch(""); loadHistory({ search: "", offset: 0 }); }} disabled={historyLoading}>Clear</button>}</div>
                </form>
                {historyError && <p className={styles.error} role="alert">{historyError}</p>}
                {historyLoading ? <div className={styles.emptyState}>Loading saved questions…</div> : history.length === 0 ? historyError ? null : <div className={styles.emptyState}><span className={styles.emptyIcon}>◷</span><strong>{historyAppliedSearch ? "No matching history" : "No saved questions yet"}</strong><p>{historyAppliedSearch ? "Try another phrase or clear the search." : "Questions will appear here after the assistant returns an answer."}</p></div> : <ul className={styles.historyList}>{history.map((item) => <li className={styles.historyItem} key={item.id}>
                  <div className={styles.historyItemMain}><strong dir="auto">{item.question}</strong><span>{formatDate(item.created_at)} · {item.grounded ? "Grounded answer" : "Not grounded"}</span></div>
                  <div className={styles.historyItemActions}><button className={styles.historyOpenButton} type="button" onClick={() => void openHistoryItem(item)} disabled={historyDetailLoadingId !== null || historyDeleteId !== null}>{historyDetailLoadingId === item.id ? "Opening…" : "Open answer →"}</button><button className={styles.historyDeleteButton} type="button" onClick={() => void removeHistoryItem(item)} disabled={historyDeleteId !== null || historyDetailLoadingId !== null} aria-label="Delete saved question" title="Delete saved question">{historyDeleteId === item.id ? "…" : "×"}</button></div>
                </li>)}</ul>}
                <div className={styles.historyPagination}>
                  <span>{history.length ? `Showing ${historyOffset + 1}–${historyOffset + history.length}` : "No results"}{historyHasMore ? "+" : ""}</span>
                  <div><button className={styles.historyPageButton} type="button" onClick={() => loadHistory({ offset: Math.max(0, historyOffset - 20) })} aria-busy={historyLoading} disabled={historyLoading || historyOffset === 0}>← Previous</button><button className={styles.historyPageButton} type="button" onClick={() => loadHistory({ offset: historyOffset + 20 })} aria-busy={historyLoading} disabled={historyLoading || !historyHasMore}>Next →</button></div>
                </div>
                <p className={styles.historyFootnote}>Search checks both saved questions and answer text. Results are newest first; pagination loads older matching entries from the database.</p>
              </section>

              <section className={styles.panel} id="documents">
                <div className={styles.panelHeading}><div><p className={styles.eyebrow}>KNOWLEDGE BASE</p><h2>Document library</h2><p>Manage the files available to your AI assistant.</p></div><span className={styles.panelTag}>{documents.length} FILES</span></div>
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
                {documentsLoading ? <div className={styles.emptyState}>Loading your document library…</div> : documents.length === 0 ? <div className={styles.emptyState}><span className={styles.emptyIcon}>▤</span><strong>No documents yet</strong><p>Upload a PDF, TXT or Markdown file to give your assistant a knowledge base.</p></div> : visibleDocuments.length === 0 ? <div className={styles.emptyState}><strong>No matching documents</strong><p>Try another filename or format filter.</p><button type="button" className={styles.clearFiltersButton} onClick={() => { setDocumentSearch(""); setDocumentType("all"); }}>Clear filters</button></div> : <div className={styles.documentList}>{visibleDocuments.map((document) => <article className={styles.documentRow} key={document.id}><div className={styles.fileIcon}>{document.filename.toLowerCase().endsWith(".pdf") ? "PDF" : document.filename.toLowerCase().endsWith(".md") ? "MD" : "TXT"}</div><div className={styles.documentInfo}><strong title={document.filename}>{document.filename}</strong><span>{document.n_chunks} indexed passages · Added {formatDate(document.created_at)}</span></div><span className={styles.indexedStatus}><span className={styles.statusDot} /> INDEXED</span><button className={styles.deleteButton} onClick={() => void removeDocument(document)} disabled={deletingId !== null} aria-label={`Delete ${document.filename}`} title="Delete document">{deletingId === document.id ? "…" : "×"}</button></article>)}</div>}
              </section>
            </div>

            <aside className={styles.sideColumn}>
              <section className={styles.panel}>
                <div className={styles.panelHeading}><div><p className={styles.eyebrow}>INGESTION</p><h2>Add documents</h2></div><span className={styles.uploadIcon}>↑</span></div>
                <form className={styles.uploadForm} onSubmit={upload}>
                  <label className={styles.dropZone} htmlFor="document-file"><span className={styles.uploadGlyph}>↑</span><strong>{file ? file.name : "Choose a document"}</strong><span>Browse files from your device</span><input ref={fileInput} id="document-file" type="file" accept={ACCEPTED_EXTENSIONS.join(",")} disabled={uploading} onChange={(e) => { setFile(e.target.files?.[0] ?? null); setUploaded(null); setUploadError(null); }} /></label>
                  <p className={styles.hint}>PDF, TXT or MD · Maximum file size 10 MB</p>
                  {fileProblem && <p className={styles.error} role="alert">{fileProblem}</p>}
                  {uploadError && <p className={styles.error} role="alert">{uploadError}</p>}
                  {uploaded && <p className={styles.success} role="status">Uploaded {uploaded.filename} · {uploaded.n_chunks} passages indexed.</p>}
                  <button className={styles.primaryButtonFull} aria-busy={uploading} disabled={!file || uploading || fileProblem !== null}>{uploading ? "Uploading and indexing…" : "Upload document"}</button>
                </form>
                <div className={styles.uploadNote}><span>ⓘ</span><p>The first upload may take longer while the embedding model loads. Indexing completes before the document appears in your library.</p></div>
              </section>
              <section className={styles.panel}><div className={styles.panelHeading}><div><p className={styles.eyebrow}>HOW IT WORKS</p><h2>Transparent retrieval</h2></div></div><ol className={styles.steps}><li><span>01</span><div><strong>Upload</strong><p>Your document is parsed and divided into passages.</p></div></li><li><span>02</span><div><strong>Retrieve</strong><p>Relevant passages are found for each question.</p></div></li><li><span>03</span><div><strong>Inspect</strong><p>Review the cited sources behind the answer.</p></div></li></ol></section>
            </aside>
          </div>
          <footer className={styles.footer}>KNOWLEDGE STUDIO <span>·</span> Answers should always be checked against their cited sources.</footer>
        </div>
      </main>
    </div>
  );
}
