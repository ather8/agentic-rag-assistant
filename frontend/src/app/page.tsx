"use client";

import { useCallback, useEffect, useState } from "react";
import styles from "./page.module.css";
import { listDocuments, deleteDocument, type UploadedDocument } from "./lib";
import { AskPanel, useAsk } from "./components/AskPanel";
import { HistoryPanel, useQueryHistory } from "./components/HistoryPanel";
import { LibraryPanel } from "./components/LibraryPanel";
import { Navigation, SECTIONS, useActiveSection } from "./components/Navigation";
import { OverviewPanel } from "./components/OverviewPanel";
import { UploadPanel } from "./components/UploadPanel";

export default function Home() {
  const [documents, setDocuments] = useState<UploadedDocument[]>([]);
  const [documentsLoading, setDocumentsLoading] = useState(true);
  const [documentsError, setDocumentsError] = useState<string | null>(null);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<number | null>(null);
  // A new answer reloads the history; opening a saved item shows it in the Ask panel
  const saved = useQueryHistory();
  const ask = useAsk(() => saved.loadHistory({ offset: 0 }));
  const activeSection = useActiveSection();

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

  return (
    <div className={styles.appShell}>
      <aside className={styles.sidebar}>
        <div className={styles.brand}>
          <div className={styles.brandMark}>✳</div>
          <div><strong>KNOWLEDGE STUDIO</strong><span>YOUR PRIVATE LIBRARY</span></div>
        </div>
        <div className={styles.workspaceBadge}><span className={styles.avatar}>AI</span><div><strong>Research workspace</strong><span>Private knowledge base</span></div></div>
        <p className={styles.navLabel}>WORKSPACE</p>
        <Navigation active={activeSection} />
        <p className={styles.navLabel}>SYSTEM</p>
        <div className={styles.systemStatus}><span className={styles.statusDot} /><div><strong>Workspace secured</strong><span>Authenticated session</span></div></div>
        <div className={styles.sidebarFooter}><span className={styles.avatar}>U</span><div><strong>Workspace user</strong><span>Private access</span></div></div>
      </aside>

      <main className={styles.main}>
        <header className={styles.topbar}><div className={styles.breadcrumb}>WORKSPACE <span>›</span> <strong>{SECTIONS.find(({ id }) => id === activeSection)?.label}</strong></div><div className={styles.topStatus}><span className={styles.statusDot} /> AUTHENTICATED</div></header>
        <div className={styles.content}>
          <div className={styles.pageHeading}>
            <div><p className={styles.eyebrow}>DOCUMENT INTELLIGENCE</p><h1>Your knowledge workspace</h1><p className={styles.subtitle}>A live view of your indexed library, with direct access to research and source inspection.</p></div>
            <button className={styles.secondaryButton} onClick={() => void refreshDocuments()} disabled={documentsLoading}>↻ <span>{documentsLoading ? "Refreshing…" : "Refresh data"}</span></button>
          </div>

          <div className={styles.workspaceGrid}>
            <div className={styles.primaryColumn}>
              <AskPanel ask={ask} />
              <OverviewPanel documents={documents} documentsLoading={documentsLoading} documentsError={documentsError} />
              <LibraryPanel documents={documents} documentsLoading={documentsLoading} documentsError={documentsError} deleteError={deleteError} deletingId={deletingId} removeDocument={removeDocument} />
              <HistoryPanel saved={saved} onOpen={ask.showSaved} />
            </div>

            <aside className={styles.sideColumn}>
              <UploadPanel onUploaded={refreshDocuments} />
              <section className={styles.panel}><div className={styles.panelHeading}><div><p className={styles.eyebrow}>HOW IT WORKS</p><h2>Transparent retrieval</h2></div></div><ol className={styles.steps}><li><span>01</span><div><strong>Upload</strong><p>Your document is parsed and divided into passages.</p></div></li><li><span>02</span><div><strong>Retrieve</strong><p>Relevant passages are found for each question.</p></div></li><li><span>03</span><div><strong>Inspect</strong><p>Review the cited sources behind the answer.</p></div></li></ol></section>
            </aside>
          </div>
          <footer className={styles.footer}>KNOWLEDGE STUDIO <span>·</span> Answers should always be checked against their cited sources.</footer>
        </div>
      </main>
    </div>
  );
}
