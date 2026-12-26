import { useEffect, useState } from "react";
import styles from "../page.module.css";
import { listHistory, exportHistory, getHistoryItem, deleteHistoryItem, formatDate, type HistoryDetail, type HistorySummary } from "../lib";

export function useQueryHistory() {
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

  async function openHistoryItem(item: HistorySummary, onOpen: (saved: HistoryDetail) => void) {
    setHistoryDetailLoadingId(item.id);
    setHistoryError(null);
    try {
      const saved = await getHistoryItem(item.id);
      onOpen(saved);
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
      loadHistory(history.length === 1 && historyOffset >= 20 ? { offset: historyOffset - 20 } : {});
    } catch (e) {
      setHistoryError(e instanceof Error ? e.message : "Could not delete this history item.");
    } finally {
      setHistoryDeleteId(null);
    }
  }

  return { history, historyLoading, historySearch, setHistorySearch, historyAppliedSearch, historyOffset, historyHasMore, historyError, historyExporting, historyDetailLoadingId, historyDeleteId, loadHistory, handleExportHistory, openHistoryItem, removeHistoryItem };
}

type Props = { saved: ReturnType<typeof useQueryHistory>; onOpen: (item: HistoryDetail) => void };

export function HistoryPanel({ saved, onOpen }: Props) {
  const { history, historyLoading, historySearch, setHistorySearch, historyAppliedSearch, historyOffset, historyHasMore, historyError, historyExporting, historyDetailLoadingId, historyDeleteId, loadHistory, handleExportHistory, openHistoryItem, removeHistoryItem } = saved;
  return (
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
                  <div className={styles.historyItemActions}><button className={styles.historyOpenButton} type="button" onClick={() => void openHistoryItem(item, onOpen)} disabled={historyDetailLoadingId !== null || historyDeleteId !== null}>{historyDetailLoadingId === item.id ? "Opening…" : "Open answer →"}</button><button className={styles.historyDeleteButton} type="button" onClick={() => void removeHistoryItem(item)} disabled={historyDeleteId !== null || historyDetailLoadingId !== null} aria-label="Delete saved question" title="Delete saved question">{historyDeleteId === item.id ? "…" : "×"}</button></div>
                </li>)}</ul>}
                <div className={styles.historyPagination}>
                  <span>{history.length ? `Showing ${historyOffset + 1}–${historyOffset + history.length}` : "No results"}{historyHasMore ? "+" : ""}</span>
                  <div><button className={styles.historyPageButton} type="button" onClick={() => loadHistory({ offset: Math.max(0, historyOffset - 20) })} aria-busy={historyLoading} disabled={historyLoading || historyOffset === 0}>← Previous</button><button className={styles.historyPageButton} type="button" onClick={() => loadHistory({ offset: historyOffset + 20 })} aria-busy={historyLoading} disabled={historyLoading || !historyHasMore}>Next →</button></div>
                </div>
                <p className={styles.historyFootnote}>Search checks both saved questions and answer text. Results are newest first; pagination loads older matching entries from the database.</p>
              </section>
  );
}
